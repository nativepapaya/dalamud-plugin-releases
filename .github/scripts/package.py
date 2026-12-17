import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


BASELINE = Path(__file__).resolve().parents[2] / "WrathCombo-1.0.4.2901.zip"


def commit(path):
    # Without an initialized submodule, git would return the parent repo's HEAD.
    if not (path / ".git").exists():
        raise SystemExit(f"Missing Git checkout: {path}")
    return subprocess.check_output(["git", "-C", path, "rev-parse", "HEAD"], text=True).strip()


def licenses(root, version):
    project = ET.parse(root / "WrathCombo/WrathCombo.csproj")
    speech = project.find("ItemGroup/PackageReference[@Include='System.Speech']").attrib["Version"]
    api = ET.parse(root / "WrathCombo.API/WrathCombo.API.csproj")
    api_version = api.findtext("PropertyGroup/PackageVersion")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){2,3}", speech) or not api_version:
        raise SystemExit("Expected explicit System.Speech and WrathCombo.API versions")
    if api.findtext("PropertyGroup/PackageLicenseExpression") != "AGPL-3.0-only":
        raise SystemExit("Review the changed WrathCombo.API license before packaging")

    sources = f"""Wrath Combo (Synced Openers) {version}
Unofficial build by nativepapaya. Modified December 2026 to add synced openers.
Wrath Combo (BSD-3-Clause) - source and build instructions:
https://github.com/nativepapaya/WrathCombo/tree/{commit(root)}
Clone with submodules to retrieve the exact dependencies.

WrathCombo.API {api_version} (AGPL-3.0-only) by {api.findtext('PropertyGroup/Authors')}:
https://github.com/PunishXIV/WrathCombo.API/tree/{commit(root / 'WrathCombo.API')}
ECommons (MIT):
https://github.com/NightmareXIV/ECommons/tree/{commit(root / 'ECommons')}
PunishLib (BSD-3-Clause):
https://github.com/PunishXIV/PunishLib/tree/{commit(root / 'PunishLib')}
System.Speech {speech} (MIT) © Microsoft Corporation. All rights reserved.
https://github.com/dotnet/runtime/tree/v{speech}/src/libraries/System.Speech
"""
    packages = Path(os.environ.get("NUGET_PACKAGES", Path.home() / ".nuget/packages"))
    notices = packages / "system.speech" / speech / "THIRD-PARTY-NOTICES.TXT"
    with ZipFile(BASELINE) as baseline:
        return {
            "Sources.txt": sources,
            "WrathCombo.txt": (root / "LICENSE").read_bytes(),
            "ECommons.txt": (root / "ECommons/LICENSE.md").read_bytes(),
            "PunishLib.txt": (root / "PunishLib/LICENCE.md").read_bytes(),
            "System.Speech-notices.txt": notices.read_bytes(),
            "System.Speech.txt": baseline.read("licenses/System.Speech.txt"),
            "WrathCombo.API-AGPL-3.0.txt": baseline.read("licenses/WrathCombo.API-AGPL-3.0.txt"),
        }


def package(root, output):
    with ZipFile(root / "WrathCombo/bin/Release/WrathCombo/latest.zip") as build:
        version = json.loads(build.read("WrathCombo.json"))["AssemblyVersion"]
        texts = licenses(root, version)
        seen = set()
        output.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(output, "x", compression=ZIP_DEFLATED) as asset:
            for entry in build.infolist():
                name = entry.filename.replace("\\", "/")
                key = name.casefold()
                if key.endswith(("/", ".pdb")) or key.startswith("licenses/"):
                    continue
                if key in seen or ":" in name or any(not p.rstrip(" .") for p in name.split("/")):
                    raise SystemExit(f"Unsafe or duplicate package entry: {name!r}")
                seen.add(key)
                with build.open(entry) as src, asset.open(name, "w") as dst:
                    shutil.copyfileobj(src, dst)
            for name, text in texts.items():
                asset.writestr(f"licenses/{name}", text)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: package.py <fork_checkout> <output.zip>")
    package(Path(sys.argv[1]), Path(sys.argv[2]))
