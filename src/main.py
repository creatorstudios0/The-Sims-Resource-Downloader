from __future__ import annotations
from TSRUrl import TSRUrl
from TSRDownload import TSRDownload
from logger import logger
from exceptions import *
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from TSRSession import TSRSession
from branding import logStartupBanner
from config import CONFIG, CURRENT_DIR
import clipboard, time, os


def processTarget(url: TSRUrl, tsrdlsession: str, downloadPath: str):
    try:
        downloader = TSRDownload(url, tsrdlsession)
        downloader.init()
        downloader.download(downloadPath)
        logger.info(f"Completed download for: {url.url}")
        return url, True
    except Exception as e:
        logger.error(f"Download failed for {url.url}: {e}")
        return url, False


def finish_downloads():
    # Only the console loop changes queue state and writes its snapshot.
    finished = [item_id for item_id, future in runningDownloads.items() if future.done()]
    if not finished:
        return
    for item_id in finished:
        _, success = runningDownloads.pop(item_id).result()
        logger.debug(f"Removing {item_id} from queue")
        sessionStats["downloaded" if success else "failed"] += 1
    updateUrlFile()
    if not runningDownloads:
        logger.info(
            f"All downloads completed. "
            f"Session total: {sessionStats['downloaded']} downloaded, "
            f"{sessionStats['failed']} failed."
        )


def updateUrlFile():
    logger.debug(f"Updating URL file")
    if not CONFIG["saveDownloadQueue"]:
        return
    target = Path(CURRENT_DIR) / "urls.txt"
    urls = "\n".join(DETAILS_URL + str(item_id) for item_id in [*runningDownloads, *downloadQueue, *vipItemIds])
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                prefix=".console-queue-", suffix=".tmp", delete=False) as output:
            temporary = Path(output.name)
            output.write(urls)
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    DETAILS_URL = "https://www.thesimsresource.com/downloads/details/id/"
    lastPastedText = ""
    runningDownloads: dict[int, Future] = {}
    downloadQueue: list[int] = []
    vipItemIds: list[int] = []
    sessionStats = {"downloaded": 0, "failed": 0}

    logStartupBanner(logger)

    logger.debug(f'downloadDirectory: {CONFIG["downloadDirectory"]}')
    logger.debug(f'maxActiveDownloads: {CONFIG["maxActiveDownloads"]}')
    logger.debug(f'saveDownloadQueue: {CONFIG["saveDownloadQueue"]}')
    logger.debug(f'debug: {CONFIG["debug"]}')

    os.makedirs(CONFIG["downloadDirectory"], exist_ok=True)
    logger.info(f'Download directory: {CONFIG["downloadDirectory"]}')

    session = None
    sessionId = None
    if os.path.exists(CURRENT_DIR + "/session"):
        with open(CURRENT_DIR + "/session", "r") as f:
            sessionId = f.read()

    while session is None:
        session = TSRSession(sessionId)
        if hasattr(session, "tsrdlsession") and session.tsrdlsession != "":
            with open(CURRENT_DIR + "/session", "w") as f:
                f.write(session.tsrdlsession)
            logger.info("Saved TSR download session is valid")

    if os.path.exists(CURRENT_DIR + "/urls.txt") and CONFIG["saveDownloadQueue"]:
        with open(CURRENT_DIR + "/urls.txt", encoding="utf-8-sig") as f:
            urls_content = f.read()
        for url in urls_content.split("\n"):
            if not url.strip():
                continue
            try:
                url = TSRUrl(url)
                if url.isVipExclusive():
                    logger.info(f"Url is still a VIP exclusive: {url.url}")
                    vipItemIds.append(url.itemId)
                    continue

                if url.itemId in downloadQueue:
                    continue
                downloadQueue.append(url.itemId)
            except InvalidURL:
                continue

    logger.info(
        "The tool is now ready to be used. Simply copy links from The Sims Resource and the tool will automatically download them for you."
    )

    executor = ThreadPoolExecutor(max_workers=CONFIG["maxActiveDownloads"])
    try:
        while True:
            finish_downloads()
            try:
                pastedText = clipboard.paste()
            except Exception:
                pastedText = lastPastedText

            if lastPastedText == pastedText:
                for item_id in downloadQueue[:]:
                    if len(runningDownloads) == CONFIG["maxActiveDownloads"]:
                        break

                    url = TSRUrl(DETAILS_URL + str(item_id))
                    logger.info(f"Moved {url.url} from queue to downloading")
                    runningDownloads[url.itemId] = executor.submit(
                        processTarget,
                        url,
                        session.tsrdlsession,
                        CONFIG["downloadDirectory"],
                    )
                    downloadQueue.remove(url.itemId)

                    if len(downloadQueue) == 0:
                        logger.info("Queue is now empty")
            else:
                lastPastedText = pastedText
                for line in pastedText.split("\n"):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        url = TSRUrl(line)
                    except InvalidURL:
                        continue

                    if url.itemId in runningDownloads:
                        logger.info(f"Url is already being downloaded: {url.url}")
                        continue
                    if url.itemId in downloadQueue:
                        logger.info(
                            f"Url is already in queue (#{downloadQueue.index(url.itemId)}): {url.url}"
                        )
                        continue

                    if url.itemId in vipItemIds:
                        logger.info(f"Url is currently a VIP exclusive: {url.url}")
                        continue
                    elif url.isVipExclusive():
                        logger.info(
                            "Url is currently a VIP exclusive, "
                            + (
                                "storing url for later: "
                                if CONFIG["saveDownloadQueue"]
                                else "unable to download: "
                            )
                            + f"{url.url}"
                        )
                        vipItemIds.append(url.itemId)
                        updateUrlFile()
                        continue

                    requirements = TSRUrl.getRequiredItems(url)
                    logger.info(f"Found valid url in clipboard: {url.url}")
                    if len(requirements) != 0:
                        logger.info(f"{url.url} has {len(requirements)} requirements")
                    for req_url in [url, *requirements]:
                        if req_url.itemId in runningDownloads:
                            logger.info(f"Url is already being downloaded: {req_url.itemId}")
                            continue
                        if req_url.itemId in downloadQueue:
                            logger.info(
                                f"Url is already in queue (#{downloadQueue.index(req_url.itemId)}): {req_url.url}"
                            )
                            continue
                        if len(runningDownloads) == CONFIG["maxActiveDownloads"]:
                            logger.info(
                                f"Added url to queue (#{len(downloadQueue)}): {req_url.url}"
                            )
                            downloadQueue.append(req_url.itemId)
                        else:
                            runningDownloads[req_url.itemId] = executor.submit(
                                processTarget,
                                req_url,
                                session.tsrdlsession,
                                CONFIG["downloadDirectory"],
                            )
                    updateUrlFile()

            time.sleep(0.5)

    except KeyboardInterrupt:
        logger.info("Shutting down... waiting for active downloads to finish.")
        executor.shutdown(wait=True)
        finish_downloads()
        logger.info("All downloads finished. Goodbye!")
