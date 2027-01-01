"""Fresh local computer clock for Alphonse; no network or GPU calls."""
from datetime import datetime
import functools
import re

def now():
    return datetime.now().astimezone()

def display(value=None):
    t=value or now()
    offset=t.strftime("%z")
    offset=offset[:3]+":"+offset[3:] if len(offset)==5 else offset
    return f"{t.strftime('%A, %B')} {t.day}, {t.year} · {t.strftime('%I:%M:%S %p').lstrip('0')} ({t.tzname() or 'local time'}, UTC{offset})"

def prompt():
    t=now()
    return ("\nCURRENT COMPUTER CLOCK (trusted application context): "+display(t)+
            ". ISO local timestamp: "+t.isoformat(timespec="seconds")+
            ". This is Mel's computer time at request creation, not the GPU server time. "
            "Use this date for calendar and age calculations; do not treat old memory timestamps as the current date. "
            "For a different timezone ask for the timezone if unknown. Never claim this clock tracks elapsed time after the request.")

def answer(text):
    if not isinstance(text,str):return None
    t=re.sub(r"(?i)^(?:al|alphonse)[,:]\s*","",text.strip()).lower().strip(" ?!.")
    if re.fullmatch(r"(?:what(?:'s| is) (?:the (?:current |local )?(?:date|time)|today's date|the date and time)|what time is it(?: now)?|what day is it(?: today)?|what date is it(?: today)?|what day is today|what(?:'s| is) today's date|/clock|/time)",t):
        return display()
    return None

def wrap_context(original):
    @functools.wraps(original)
    def wrapped(*args,**kwargs):
        data=dict(original(*args,**kwargs))
        data["system"]=str(data.get("system") or "")+prompt()
        return data
    return wrapped

def wrap_handle(original):
    @functools.wraps(original)
    def wrapped(backstage,text):
        result=answer(text)
        return result if result is not None else original(backstage,text)
    return wrapped
