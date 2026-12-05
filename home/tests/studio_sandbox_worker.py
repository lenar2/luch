"""Single-host isolated staging worker; no real user resource or public issuer."""
import argparse,contextlib,fcntl,pathlib,sqlite3,sys,time
from test_studio_core_binding import run_saved_manifest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"app"))
import studio_sandbox as jobs

@contextlib.contextmanager
def worker_lock(db):
    # Stable sidecar inode; never unlink it. All workers for this isolated
    # database must use this entrypoint on the same host/filesystem.
    path=db.resolve()
    with path.with_name(path.name+".worker.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError("isolated worker already active") from None
        try:yield
        finally:fcntl.flock(lock,fcntl.LOCK_UN)

def process_one(c,stage,sdk,runner=run_saved_manifest):
    job=jobs.claim(c)
    if not job:return None
    jobid,uid,manifest=job
    try:report=runner(stage,sdk,manifest)
    except (Exception,SystemExit):
        jobs.finish(c,jobid,uid,manifest,None)
        return False
    return jobs.finish(c,jobid,uid,manifest,report)

def run(db,stage,sdk,watch=False):
    if not jobs.enabled():raise RuntimeError("isolated sandbox not enabled")
    if not db.is_file():raise RuntimeError("isolated Studio database missing")
    with worker_lock(db),contextlib.closing(sqlite3.connect(db)) as c:
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        recovered=jobs.recover_interrupted(c)
        if recovered:print(f"Marked {recovered} interrupted run(s); no automatic replay",flush=True)
        while True:
            result=process_one(c,stage,sdk)
            if result is False:print("Sandbox run did not commit a successful result",file=sys.stderr,flush=True)
            if not watch:return 1 if result is False else 0
            if result is None:time.sleep(2)

def main():
    a=argparse.ArgumentParser()
    for arg in ("db","stage","sdk"):a.add_argument(arg,type=pathlib.Path)
    a.add_argument("--watch",action="store_true",help="Continuously consume explicit queued jobs on isolated staging")
    args=a.parse_args()
    try:raise SystemExit(run(args.db,args.stage,args.sdk,args.watch))
    except RuntimeError as exc:raise SystemExit(str(exc))
    except KeyboardInterrupt:raise SystemExit(130)
if __name__=="__main__":main()
