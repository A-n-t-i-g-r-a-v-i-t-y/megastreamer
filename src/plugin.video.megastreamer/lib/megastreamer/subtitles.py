import os
import re


SUBTITLE_EXTENSIONS = (".srt", ".ass", ".ssa", ".vtt")
SUBTITLE_FOLDERS = ("subs", "subtitles", "legendas")
MEDIA_EXTENSIONS = (
    ".mp4", ".mkv", ".avi", ".flv", ".mov", ".wmv", ".mpg", ".mpeg", ".m4v",
    ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac",
)


def _name(node):
    return node.get("a", {}).get("n", "")


def _stem(name):
    return os.path.splitext(name)[0]


def _matches_video(subtitle_name, video_name):
    subtitle_stem = _stem(subtitle_name).casefold()
    video_stem = _stem(video_name).casefold()
    if subtitle_stem == video_stem:
        return True
    return subtitle_stem.startswith(video_stem) and subtitle_stem[len(video_stem):len(video_stem) + 1] in (".", "-", "_", " ")


def _language_priority(name):
    stem = _stem(name).casefold()
    tokens = [token for token in re.split(r"[. _-]+", stem) if token]
    joined = "-".join(tokens)
    if "pt-br" in joined or "ptb" in tokens or "por-br" in joined:
        return 0
    if "pt" in tokens or "por" in tokens or "pob" in tokens:
        return 1
    return 2


def find_sidecar_subtitles(files, video_handle):
    """Return subtitle nodes associated with a MEGA video node.

    Same-directory subtitles must share the video's basename. In a recognized
    subtitle subfolder, all subtitles are accepted only when the parent has a
    single playable media file; otherwise basename matching remains strict.
    """
    video = files.get(video_handle)
    if not video:
        return []

    video_parent = video.get("p")
    video_name = _name(video)
    sibling_media_count = sum(
        1
        for node in files.values()
        if node.get("p") == video_parent
        and node.get("t") == 0
        and _name(node).casefold().endswith(MEDIA_EXTENSIONS)
    )

    subtitle_folder_handles = {
        node.get("h")
        for node in files.values()
        if node.get("p") == video_parent
        and node.get("t") == 1
        and _name(node).casefold() in SUBTITLE_FOLDERS
    }

    matches = []
    for node in files.values():
        if node.get("t") != 0 or not _name(node).casefold().endswith(SUBTITLE_EXTENSIONS):
            continue
        parent = node.get("p")
        same_directory = parent == video_parent
        in_subtitle_folder = parent in subtitle_folder_handles
        if not same_directory and not in_subtitle_folder:
            continue
        if _matches_video(_name(node), video_name) or (in_subtitle_folder and sibling_media_count == 1):
            matches.append(node)

    return sorted(matches, key=lambda node: (_language_priority(_name(node)), _name(node).casefold()))
