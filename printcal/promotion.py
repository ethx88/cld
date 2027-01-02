"""Private checked-directory promotion for build and package."""
import shutil
import stat
import tempfile
from pathlib import Path


def promote(stage, out, *, kind):
    """Promote a checked stage, retaining a recovery path on failed restoration.

    This handles synchronous local I/O errors, not crashes or concurrent writers.
    """
    if kind not in ("build", "package"):
        raise ValueError("unknown promotion kind")
    try:
        mode = out.lstat().st_mode
    except FileNotFoundError:
        stage.rename(out)
        return
    if not stat.S_ISDIR(mode):
        raise OSError(f"{kind}: destination is not a regular directory: {out}")

    # Outside the caller's stage cleanup: it must never destroy prior output
    # while it may still need manual recovery.
    backup = Path(tempfile.mkdtemp(prefix=f".previous-{kind}-", dir=out.parent))
    previous = backup / out.name
    try:
        out.rename(previous)
    except OSError as error:
        try:
            backup.rmdir()  # only remove an empty container; never prior data
        except OSError:
            raise OSError(f"{kind}: could not move prior output; inspect recovery path {previous}") from error
        raise

    try:
        stage.rename(out)
    except OSError as error:
        # Observe absence, including dangling links. This is not an atomic
        # no-replace rename; the caller must exclude concurrent writers.
        try:
            out.lstat()
        except FileNotFoundError:
            try:
                previous.rename(out)
            except OSError as recovery_error:
                raise OSError(f"{kind}: restoration failed; inspect recovery path {previous}") from recovery_error
        except OSError as inspection_error:
            raise OSError(f"{kind}: cannot inspect destination; prior output retained at {previous}") from inspection_error
        else:
            raise OSError(f"{kind}: destination occupied; prior output retained at {previous}") from error
        try:
            backup.rmdir()
        except OSError:
            error.add_note(f"{kind}: restored prior output; could not remove empty backup directory {backup}")
        raise  # the original promotion error, including errno and arguments

    try:
        shutil.rmtree(backup)
    except OSError as error:
        # New output is already promoted; a partially deleted backup is not
        # a valid source for rollback. Report failure, retaining what remains.
        raise OSError(f"{kind}: new output promoted; prior backup cleanup failed at {previous}") from error
