"""Qt chat controller. Network and inference stay on a worker; all edits stay on GUI thread."""
import queue,threading
from PySide6.QtCore import QObject,QTimer,Qt
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QScrollArea,QLabel,
    QPushButton,QCheckBox,QPlainTextEdit,QComboBox,QMessageBox)
from . import brain,context as ctx

def plain_label(text=""):
    w=QLabel(text);w.setTextFormat(Qt.TextFormat.PlainText);w.setWordWrap(True);return w
def button(layout,title,fn):
    w=QPushButton(title);w.clicked.connect(fn);layout.addWidget(w);return w
def scroll_dialog(d,body):
    area=QScrollArea();area.setWidgetResizable(True);area.setWidget(body)
    layout=QVBoxLayout(d);layout.addWidget(area)
    d.setSizeGripEnabled(True)
    screen=d.screen().availableGeometry()
    d.resize(min(680,screen.width()-40),min(690,screen.height()-70))

def preferences(parent):
    initial=brain.settings();d=QDialog(parent);d.setWindowTitle("Alphonse · Chat settings")
    body=QWidget();l=QVBoxLayout(body)
    l.addWidget(plain_label("Model (already installed; no downloads)"))
    model=QComboBox();model.addItems(list(brain.MODELS));model.setCurrentText(initial["model"]);l.addWidget(model)
    l.addWidget(plain_label("Gemma can inspect attached art. Qwen is text-only. Both use CPU and unload after the reply to spare GPU memory."))
    l.addWidget(plain_label("Personality"));persona=QComboBox();persona.addItems(list(brain.PERSONAS));persona.setCurrentText(initial["persona"]);l.addWidget(persona)
    l.addWidget(plain_label("Saved artistic rules — one rule per line. Edit or delete rules here. Only these rules persist; chat history is session-only."))
    rules=QPlainTextEdit("\n".join(initial["rules"]));rules.setMinimumHeight(160);l.addWidget(rules)
    def save():
        rows=[x.strip() for x in rules.toPlainText().splitlines() if x.strip()]
        if len(rows)>60 or any(len(x)>500 for x in rows):
            QMessageBox.warning(d,"Rules","Use up to 60 rules, 500 characters per line.");return
        try:brain.save_settings({"model":model.currentText(),"persona":persona.currentText(),"rules":rows})
        except Exception as e:QMessageBox.warning(d,"Settings",str(e));return
        d.accept()
    button(l,"Save settings",save);button(l,"Cancel",d.reject);scroll_dialog(d,body);d.exec()

class Controller(QObject):
    def __init__(self,parent,layout,history,field,send,status,provider,execute,mascot=None):
        super().__init__(parent);self.parent_widget=parent;self.history_widget=history;self.field=field;self.send=send;self.status=status
        self.provider=provider;self.execute=execute;self.mascot=mascot
        self.history=[];self.scope=None;self.pending=None;self.busy=False;self.active=True
        self.mail=queue.Queue();self.timer=QTimer(self);self.timer.setInterval(130);self.timer.timeout.connect(self.poll)
        self.options=QWidget();l=QVBoxLayout(self.options);l.setContentsMargins(0,0,0,0);l.setSpacing(4)
        row=QHBoxLayout();l.addLayout(row)
        self.settings_btn=button(row,"Chat settings…",self.open_settings)
        self.clear_btn=button(row,"New chat",self.clear)
        self.attach=QCheckBox("Include artwork (Gemma)");self.attach.setToolTip("Send up to two 640px images to your local model for this message. Off by default.");l.addWidget(self.attach)
        self.academy=QCheckBox("Include Academy rules");self.academy.setChecked(False);l.addWidget(self.academy)
        self.proposal=plain_label();l.addWidget(self.proposal)
        r=QHBoxLayout();l.addLayout(r)
        self.approve=button(r,"Approve",self.apply);self.dismiss=button(r,"Dismiss",self.discard)
        index=layout.indexOf(history);layout.insertWidget(max(index,0),self.options)
        self.field.textChanged.connect(self.refresh)
        self.refresh()
        self.status.setText("Alphonse · local AI chat ready. Attach artwork for visual critique.")
    def open_settings(self):
        if self.busy:return
        preferences(self.parent_widget)
        self.refresh()
    def append(self,who,text):self.history_widget.appendPlainText(who+" · "+text+"\n")
    def clear(self):
        if self.busy:return
        self.history=[];self.scope=None;self.pending=None
        self.history_widget.clear();self.refresh()
        self.status.setText("New conversation. Saved artistic rules are unchanged.")
    def discard(self):
        self.pending=None;self.refresh();self.status.setText("Suggestion dismissed. No settings changed.")
    def refresh(self):
        if not self.active:return
        self.send.setEnabled(not self.busy and bool(self.field.toPlainText().strip()))
        for w in (self.field,self.settings_btn,self.clear_btn,self.attach,self.academy):w.setEnabled(not self.busy)
        p=brain.settings()
        self.attach.setEnabled(not self.busy and p["model"]==brain.MODELS[0])
        if p["model"]!=brain.MODELS[0]:self.attach.setChecked(False)
        self.proposal.setVisible(self.pending is not None);self.approve.setVisible(self.pending is not None);self.dismiss.setVisible(self.pending is not None)
        self.approve.setEnabled(not self.busy and self.pending is not None);self.dismiss.setEnabled(not self.busy)
        if self.pending:
            a=self.pending["action"];self.proposal.setText("Suggested action: "+a["kind"].replace("_"," ")+" → "+a["value"])
    def mood(self,name):
        if self.mascot:
            try:self.mascot.set_mood(name)
            except Exception:pass
    def submit(self):
        if not self.active or self.busy:return
        prompt=self.field.toPlainText().strip()
        if not prompt:return
        if len(prompt)>1800:
            self.status.setText("Keep each message under 1,800 characters.");return
        try:s=self.provider();p=brain.settings()
        except Exception as e:self.status.setText("Cannot chat yet: "+str(e));return
        if s["scope"]!=self.scope:
            self.history=[];self.pending=None;self.history_widget.clear();self.scope=s["scope"]
        self.pending=None;self.append("You",prompt)
        self.field.clear()
        model=p["model"];images=[(k,im.copy()) for k,im in s["images"]] if self.attach.isChecked() and model==brain.MODELS[0] else []
        data=dict(s["context"]);data["artwork_attached"]=bool(images)
        if self.academy.isChecked():data["academy_rules"]=ctx.academy_rules()
        history=list(self.history)
        self.busy=True;self.refresh();self.mood("thinking")
        self.status.setText("Alphonse is thinking locally… CPU inference may take a few minutes.")
        def work():
            try:self.mail.put((brain.ask(prompt,model,p["persona"],data,history,images,ctx.BACKSTAGE,prefs=p),None,prompt,s["token"]))
            except Exception as e:self.mail.put((None,str(e),prompt,s["token"]))
        threading.Thread(target=work,name="Alphonse-local",daemon=False).start();self.timer.start()
    def poll(self):
        try:result,error,prompt,token=self.mail.get_nowait()
        except queue.Empty:return
        self.timer.stop();self.busy=False
        if error:
            self.mood("confused");self.append("Alphonse","I couldn't finish: "+error)
            self.status.setText("Local chat failed. Previous artwork is unchanged.")
        else:
            # Replies remain visible even if the artist switched projects, but never arm stale suggestions.
            self.append("Alphonse",result["reply"])
            self.history.extend([{"role":"user","content":prompt},{"role":"assistant","content":result["reply"]}]);self.history=self.history[-6:]
            self.mood("happy")
            try:matching=self.provider()["token"]==token
            except Exception:matching=False
            if result["action"] and matching:self.pending={"action":result["action"],"token":token}
            self.status.setText("Review the suggested action." if self.pending else ("Reply ready. Project/settings changed; no action available." if not matching else "Reply ready. Nothing changed automatically."))
        self.refresh()
    def apply(self):
        if self.busy or not self.pending:return
        proposal=self.pending;a=proposal["action"]
        try:
            current=self.provider()
            if current["token"]!=proposal["token"] or brain.action_valid(a,current["context"])!=a:
                raise ValueError("The artwork or settings changed. Ask again before approving.")
            choice=QMessageBox.question(self.parent_widget,"Confirm Alphonse's suggestion",
                a["kind"].replace("_"," ")+"\n\n"+a["value"]+"\n\nApply this one action? No stencil generation will be started.")
            if choice!=QMessageBox.StandardButton.Yes:return
            current=self.provider()
            if current["token"]!=proposal["token"] or brain.action_valid(a,current["context"])!=a:
                raise ValueError("The artwork or settings changed. Ask again before approving.")
            self.pending=None;self.refresh()
            self.status.setText(self.execute(a));self.mood("happy")
        except Exception as e:self.pending=None;self.status.setText(str(e))
        self.refresh()

def attach_panel(panel):
    if hasattr(panel,"_director28"):return
    layout=panel.history.parentWidget().layout()
    c=Controller(panel,layout,panel.history,panel.input,panel.send,panel.status,lambda:ctx.studio_snapshot(panel),
                 lambda a:ctx.studio_execute(panel,a),panel.mascot)
    panel._director28=c
    mode=QCheckBox("AI chat (off = stencil directions)");mode.setChecked(True)
    layout.insertWidget(layout.indexOf(c.options),mode)
    panel.use.hide()
    saved_notes=[""]
    def switch(on):
        if c.busy:
            mode.blockSignals(True);mode.setChecked(c.active);mode.blockSignals(False);return
        if on:
            saved_notes[0]=panel.history.toPlainText();panel.history.clear()
        else:panel.history.setPlainText(saved_notes[0])
        c.active=on;c.options.setVisible(on);panel.use.setVisible(not on)
        c.history=[];c.scope=None;c.pending=None
        panel.use.setEnabled(not on and bool(panel._last))
        panel.status.setText("Local AI chat · no automatic edits." if on else "Directions mode · your note is not sent to AI.")
        c.refresh()
    mode.toggled.connect(switch)
    # Keep the existing mascot and Director Workshop button; make the taller
    # conversation card scroll independently on small laptop screens.
    card=panel.history.parentWidget()
    outer=panel.layout()
    if card is not panel and outer.indexOf(card)>=0:
        i=outer.indexOf(card);stretch=outer.stretch(i)
        area=QScrollArea(panel);area.setWidgetResizable(True);area.setMinimumHeight(120)
        outer.replaceWidget(card,area);outer.setStretch(i,stretch);area.setWidget(card)
        panel._director28_scroll=area

def submit_panel(panel):
    c=getattr(panel,"_director28",None)
    if c is None or not c.active:return False
    c.submit();return True

class GoldChat(QDialog):
    def __init__(self,host):
        super().__init__(host);self.setWindowTitle("Alphonse · Icon Gold assistant")
        body=QWidget();l=QVBoxLayout(body)
        l.addWidget(plain_label("Ask about your stencil, style references, crop, or settings. Alphonse can suggest one change at a time."))
        status=plain_label();l.addWidget(status)
        history=QPlainTextEdit();history.setReadOnly(True);history.setMinimumHeight(160);l.addWidget(history,1)
        field=QPlainTextEdit();field.setPlaceholderText("Ask Alphonse…");field.setMinimumHeight(70);field.setMaximumHeight(125);l.addWidget(field)
        row=QHBoxLayout();l.addLayout(row);send=QPushButton("Send");row.addWidget(send)
        self.c=Controller(self,l,history,field,send,status,lambda:ctx.gold_snapshot(host),lambda a:ctx.gold_execute(host,a))
        send.clicked.connect(self.c.submit)
        button(row,"Close",self.reject)
        scroll_dialog(self,body)
    def reject(self):
        if self.c.busy:self.c.status.setText("Wait for the local reply to finish before closing.");return
        super().reject()
    def closeEvent(self,event):
        if self.c.busy:event.ignore();self.c.status.setText("Wait for the local reply to finish before closing.");return
        super().closeEvent(event)

def attach_gold(host):
    menu=host.menu26.addMenu("Alphonse")
    action=menu.addAction("Ask Alphonse…")
    def launch():
        if host.work is not None:
            QMessageBox.information(host,"Alphonse","Wait for the stencil job to finish first.");return
        d=GoldChat(host);d.exec();d.deleteLater()
    action.triggered.connect(launch)
    if hasattr(host,"tools27"):host.tools27.append((action,False))
