from __future__ import annotations
from pathlib import Path
from collections.abc import Iterable

from gachicam.domain.model import Job
from gachicam.importers.dxf import load_job
from gachicam.planning.profiles import load_profiles
from gachicam.postprocessors import write_w1, write_w3, write_w4, write_w5, write_w6

WRITERS = {"W1": write_w1, "W3": write_w3, "W4": write_w4, "W5": write_w5, "W6": write_w6}


def generate_job(job: Job, output_dir: str | Path, machines=("W1", "W5")):
    """Generate machine programs from an already parsed/edited Job.

    Important for the GUI: operation order may be changed by the technologist,
    so generation must not silently reload the DXF and lose that order.
    """
    profiles = load_profiles()
    outdir = Path(output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    result = {}
    for mid in machines:
        if mid not in WRITERS:
            raise ValueError(f"Неизвестная машина {mid}")
        profile = profiles[mid]
        outfile = outdir / f"{job.source.stem}_{mid}{profile.extension}"
        WRITERS[mid](job, profile, outfile)
        result[mid] = outfile
    return result


def generate(source: str | Path, output_dir: str | Path, machines=("W1", "W5")):
    job = load_job(source)
    return job, generate_job(job, output_dir, machines)


def generate_batch(jobs: Iterable[Job], output_dir: str | Path, machines=("W1", "W5")):
    """Generate all jobs into one selected output directory.

    Output names contain both source stem and machine id, therefore W1/W5
    results cannot overwrite each other. Per-job failures are returned rather
    than aborting the complete batch.
    """
    results: dict[Path, dict] = {}
    for job in jobs:
        try:
            results[job.source] = {"files": generate_job(job, output_dir, machines), "error": None}
        except Exception as exc:
            results[job.source] = {"files": {}, "error": exc}
    return results
