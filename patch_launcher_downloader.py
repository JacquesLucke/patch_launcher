import argparse
import time
import urllib.request
from pathlib import Path
import json
import threading


def download_task(url: str, dst: Path):
    import time

    time.sleep(10)

    urllib.request.urlretrieve(url, dst)


def update_status(report_file: Path, status: str):
    with open(report_file, "w") as f:
        f.write(json.dumps({"status": status}))


def main():
    parser = argparse.ArgumentParser(
        prog="Patch Launcher Downloader",
        description="Download a file from a URL and store it on disk",
    )
    parser.add_argument("url")
    parser.add_argument("dst")
    parser.add_argument("report_file")

    args = parser.parse_args()
    dst = Path(args.dst)
    report_file = Path(args.report_file)

    start_time = time.time()

    download_thread = threading.Thread(target=download_task, args=(args.url, dst))
    download_thread.start()

    while download_thread.is_alive():
        update_status(report_file, f"downloading ({time.time() - start_time:.1f}s)")
        time.sleep(0.1)

    download_thread.join()

    report_file.unlink()


main()
