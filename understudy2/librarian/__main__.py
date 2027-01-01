import argparse,json
from pathlib import Path
from . import books, classified_chunks, import_book, scan, search, index_book, set_enabled, history, retrieval_history, inbox
from .. import knowing
from . import catalog

def main():
    p=argparse.ArgumentParser(description="Alphonse — Librarian & Reading Room")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    sub=p.add_subparsers(dest="cmd",required=True)
    for n in ("gui","scan","status","history"):sub.add_parser(n)
    a=sub.add_parser("import");a.add_argument("path",type=Path)
    a=sub.add_parser("search");a.add_argument("query");a.add_argument("--scope",choices=("all","imported","doctrine","seeing","playbook","command"),default="all");a.add_argument("--keyword-only",action="store_true")
    a.add_argument("--purpose",choices=catalog.PURPOSES,default="study");a.add_argument("--topic",choices=catalog.TOPICS,default="auto");a.add_argument("--book");a.add_argument("--include-disabled",action="store_true")
    for n in ("enable","disable","reindex","passages"):
        a=sub.add_parser(n);a.add_argument("book_id")
    a=p.parse_args();b=a.root/"backstage"
    if a.cmd=="gui":
        from .gui import launch
        launch(b);return
    if a.cmd=="scan":out=scan(b)
    elif a.cmd=="status":out={"version":catalog.VERSION,"inbox":str(inbox(b)),"books":books(b),"built_in":{v:len(knowing.corpus(v)) for v in knowing.search_volumes(b)}}
    elif a.cmd=="history":out={"latest_builtin":knowing.diagnostics(b),"history":retrieval_history(b),"imported_history":history(b)}
    elif a.cmd=="import":out=import_book(b,a.path)
    elif a.cmd=="search":out=search(b,a.query,a.scope,not a.keyword_only,purpose=a.purpose,topic=a.topic,book=a.book,include_disabled=a.include_disabled)
    elif a.cmd=="passages":out=classified_chunks(b,a.book_id)
    elif a.cmd=="reindex":out=index_book(b,a.book_id)
    elif a.cmd in ("enable","disable"):set_enabled(b,a.book_id,a.cmd=="enable");out={"enabled":a.cmd=="enable"}
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
