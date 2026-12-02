"""One explicitly enabled staging job; no real user resource or public issuer."""
import argparse,pathlib,sqlite3,sys
from test_studio_core_binding import run_saved_manifest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"app"))
import studio_sandbox as jobs
def main():
    a=argparse.ArgumentParser()
    for arg in ("db","stage","sdk"):a.add_argument(arg,type=pathlib.Path)
    args=a.parse_args()
    if not jobs.enabled():raise SystemExit("isolated sandbox not enabled")
    if not args.db.is_file():raise SystemExit("isolated Studio database missing")
    with sqlite3.connect(args.db) as c:
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        job=jobs.claim(c)
        if not job:return
        jobid,uid,manifest=job
        try:report=run_saved_manifest(args.stage,args.sdk,manifest)
        except Exception:
            jobs.finish(c,jobid,uid,manifest,None)
            raise
        if not jobs.finish(c,jobid,uid,manifest,report):
            raise SystemExit("sandbox result not committed")
if __name__=="__main__":main()
