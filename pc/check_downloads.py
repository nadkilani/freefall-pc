"""Check the public Windows download links exactly as a README visitor would."""
import hashlib
from pathlib import Path
import re
from urllib.request import urlopen


RELEASES = "https://github.com/nadkilani/jump-master/releases"


def links(markdown):
    found = {}
    for label, url in re.findall(r"\[([^\]\n]+)\]\(([^)\s]+)\)", markdown):
        label = label.strip("*").casefold()
        if label.startswith(("windows installer", "download for windows")):
            label = "windows installer"
        elif label == "sha-256 checksums":
            label = "checksums"
        elif re.fullmatch(r"release v[0-9]+\.[0-9]+\.[0-9]+", label):
            label = "release notes"
        if label in ("windows installer", "portable zip", "checksums", "release notes"):
            if label in found and found[label] != url:
                raise ValueError(f"Conflicting links for {label}")
            found[label] = url
    for label in ("windows installer", "portable zip", "checksums", "release notes"):
        if label not in found:
            raise ValueError(f"Missing README link for {label}")
    tag = found["release notes"].removeprefix(RELEASES + "/tag/")
    if tag == found["release notes"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?", tag):
        raise ValueError("Use a published Jump Master release tag")
    prefix = f"{RELEASES}/download/{tag}/"
    for label, suffix in (("windows installer", ".msi"), ("portable zip", ".zip"), ("checksums", "SHA256SUMS.txt")):
        name = found[label].removeprefix(prefix)
        if name == found[label] or not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or not name.endswith(suffix):
            raise ValueError(f"Expected a {tag} {suffix} asset for {label}")
    return found


def verify(markdown):
    urls = links(markdown)
    with urlopen(urls["release notes"], timeout=30) as page:
        if page.geturl() != urls["release notes"]:
            raise ValueError("Release notes redirected away from the tagged release")
    with urlopen(urls["checksums"], timeout=30) as manifest:
        sums = manifest.read(65536).decode("utf-8-sig")
    for label in ("windows installer", "portable zip"):
        url = urls[label]
        name = url.rsplit("/", 1)[1]
        matches = re.findall(rf"(?mi)^([a-f0-9]{{64}})[ \t]+\*?{re.escape(name)}\r?$", sums)
        if len(matches) != 1:
            raise ValueError(f"Expected one SHA-256 entry for {name}")
        with urlopen(url, timeout=45) as package:
            actual = hashlib.file_digest(package, "sha256").hexdigest()
        if actual != matches[0].lower():
            raise ValueError(f"Checksum mismatch for {name}")
        print(f"Verified {name}  {actual}")


if __name__ == "__main__":
    try:
        verify((Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"README Windows downloads failed: {exc}") from exc
