"""Offline retention for GitHub metadata/static indexes and orphan artifacts.

Never run this command with the API, worker or indexer active. Dry-run by
default. No job records, referenced evidence or authorization tombstones removed.
"""
import argparse
import json
import os
from pathlib import Path
import stat
import time

from .artifacts import Artifacts,SHA
from .config import configured_root,private_root
from .github_intake import Inbox
from .index_repository import IndexStore
from .store import Store

def retain(root:Path,days:int,*,apply:bool=False,quiesced:bool=False,now=None):
    if os.getenv("PROJECTX_PERSISTENCE","legacy")!="legacy" or (root/".postgres-storage").exists():
        raise ValueError("SQLite retention cannot manage PostgreSQL artifacts")
    if type(days) is not int or not 1<=days<=3650:
        raise ValueError("Retention days must be between 1 and 3650")
    if apply and not quiesced:
        raise ValueError("Stop API, worker and indexer; explicit quiescence confirmation required")
    root=private_root(root)
    if not (root/"jobs.db").is_file() or (root/"jobs.db").is_symlink():
        raise ValueError("Expected an existing private service database")
    store=Store(root/"jobs.db")
    inbox=Inbox(store,[],None)
    artifacts=Artifacts(root)
    info=artifacts.root.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077):
        raise ValueError("Artifact directory must be private, operator-owned and not a symlink")
    IndexStore(inbox,artifacts)
    now=time.time() if now is None else now
    cutoff=now-days*86400
    with store.transaction() as db:
        expired=db.execute("""SELECT delivery FROM github_inbox i WHERE received_at<=? OR EXISTS(
                SELECT 1 FROM github_revocations r WHERE r.installation_id=i.installation_id
                AND r.repository_id IN (0,i.repository_id))""",(cutoff,)).fetchall()
        deliveries={row["delivery"] for row in expired}
        indexes=db.execute("SELECT delivery,digest FROM repo_indexes").fetchall()
        removed_indexes=[row for row in indexes if row["delivery"] in deliveries]
        removed_digests={row["digest"] for row in removed_indexes}
        referenced={row["digest"] for row in indexes if row["delivery"] not in deliveries}
        referenced.update(row["artifact_sha256"] for row in db.execute("SELECT artifact_sha256 FROM jobs WHERE artifact_sha256 IS NOT NULL"))
        candidates=[]
        for file in artifacts.root.iterdir():
            if file.suffix!=".json" or not SHA.fullmatch(file.stem) or file.stem in referenced:continue
            file_info=file.lstat()
            if not stat.S_ISREG(file_info.st_mode) or file_info.st_uid!=os.getuid():continue
            if file.stem in removed_digests or file_info.st_mtime<=cutoff:
                candidates.append(file)
        if apply:
            db.executemany("DELETE FROM repo_indexes WHERE delivery=?",[(d,) for d in deliveries])
            db.executemany("DELETE FROM github_inbox WHERE delivery=?",[(d,) for d in deliveries])
    # Quiescence is essential: DB commit precedes file unlink so an interrupted
    # sweep leaves orphans rather than dangling live references. A later sweep
    # can remove those once they age out. Not safe with concurrent publication.
    if apply:
        for file in candidates:file.unlink(missing_ok=True)
        fd=os.open(artifacts.root,os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    return {"mode":"apply" if apply else "dry-run","inbox_rows":len(deliveries),
            "indexes":len(removed_indexes),"unreferenced_artifacts":len(candidates)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days",type=int,default=30)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--confirm-quiesced",action="store_true")
    args=parser.parse_args()
    try:result=retain(configured_root(),args.days,apply=args.apply,quiesced=args.confirm_quiesced)
    except (OSError,ValueError):parser.exit(1,"Retention refused: verify private storage, days and quiescence.\n")
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":main()
