"""Replace saved results safely: all new files, or none.

New files are first written to a temporary folder. Only when every one exists
do they take the place of the old files. If a file cannot be replaced (on
Windows, for example, because it is open in Excel), the old files are put back.
"""

import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path


def replace_files(work_in: Path, build: Callable[[Path], dict[str, Path]]) -> None:
    """Build new files in a temporary folder, then swap them all into place.

    build(folder) writes the new files into folder and returns where each one
    belongs: {file name: final path}. If build fails, nothing is touched.
    work_in must be on the same drive as the final paths.
    """
    work_in.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix=".building_", dir=work_in))
    new, old = workspace / "new", workspace / "old"
    keep_workspace = False
    try:
        new.mkdir()
        old.mkdir()
        targets = build(new)

        missing = [n for n in targets if not (new / n).is_file() or (new / n).stat().st_size == 0]
        if missing:
            raise OSError(f"These result files were not created: {', '.join(missing)}")
        for target in targets.values():
            target.parent.mkdir(parents=True, exist_ok=True)

        try:
            for name, target in targets.items():
                if target.exists():
                    os.replace(target, old / name)
                os.replace(new / name, target)
        except BaseException as problem:  # includes Ctrl+C
            not_restored = _put_back(targets, new, old)
            if not_restored:
                keep_workspace = True  # it holds the only copy of these files
                raise OSError(
                    f"{problem}. These old files could not be put back: {', '.join(not_restored)}. "
                    f"They are safe in {old}. Move them back by hand."
                ) from problem
            raise
    finally:
        if not keep_workspace:
            shutil.rmtree(workspace, ignore_errors=True)


def _put_back(targets: dict[str, Path], new: Path, old: Path) -> list[str]:
    """Undo a half-finished swap. Return the names of old files still not in place."""
    not_restored = []
    for name, target in targets.items():
        try:
            if (old / name).exists():
                os.replace(old / name, target)
            elif not (new / name).exists():
                target.unlink(missing_ok=True)  # a new file that had no old version
        except OSError:
            if (old / name).exists():
                not_restored.append(name)
    return not_restored


def publish(folder: Path, file_names: list[str], build: Callable[[Path], None]) -> None:
    """The simple case: every file belongs in the same folder."""
    folder.mkdir(parents=True, exist_ok=True)

    def build_here(temporary: Path) -> dict[str, Path]:
        build(temporary)
        return {name: folder / name for name in file_names}

    replace_files(folder.parent, build_here)


def describe_problem(problem: Exception) -> str:
    """The first lines of the message for a failed run."""
    message = f"STOPPED: {problem}"
    if isinstance(problem, PermissionError):
        message += "\nClose any result file that is open in Excel or another program, then run again."
    return message


def stopped_message(problem: Exception, folder: Path) -> str:
    """Explain a failed run, and warn that saved results are older."""
    message = describe_problem(problem)
    if folder.exists() and any(folder.iterdir()):
        message += (
            f"\nResults in outputs/{folder.name} were NOT updated. "
            "They come from the last successful run and may not match your current settings."
        )
    return message
