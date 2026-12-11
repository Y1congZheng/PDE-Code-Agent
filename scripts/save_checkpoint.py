"""Create a local archive from tracked files and Git history, excluding secrets."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="stage-01")
    args = parser.parse_args()
    if not args.label.replace("-", "").replace("_", "").isalnum():
        raise ValueError("label 仅允许字母、数字、连字符、下划线。")
    if git("status", "--porcelain").strip():
        raise ValueError("先提交源码和阶段快照，再生成存档，以保证可恢复版本明确。")
    stamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d-%H%M%S")
    folder = ROOT / "archives"
    folder.mkdir(exist_ok=True)
    prefix = f"{stamp}-{args.label}"
    bundle = folder / f"{prefix}.bundle"
    git("bundle", "create", str(bundle), "--all")
    entries = [ROOT / os.fsdecode(p) for p in git("ls-files", "-z").split(b"\0") if p]
    secret = os.environ.get("DEEPSEEK_API_KEY", "").encode()
    manifest = {"created_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
                "commit": git("rev-parse", "HEAD").decode().strip(), "files": {}}
    archive = folder / f"{prefix}.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as output:
        for path in entries:
            relative = path.relative_to(ROOT)
            if path.name == ".env" or relative.parts[0] in (".git", ".venv", ".cache", "archives"):
                raise ValueError(f"拒绝归档敏感或非源码路径: {relative}")
            content = path.read_bytes()
            if len(secret) >= 8 and secret in content:
                raise ValueError("检测到真实密钥，已停止归档；请先检查文件。")
            manifest["files"][relative.as_posix()] = hashlib.sha256(content).hexdigest()
            output.writestr("PDE-Code-Agent/" + relative.as_posix(), content)
        output.write(bundle, "PDE-Code-Agent/git-history.bundle")
        output.writestr("PDE-Code-Agent/ARCHIVE_MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    with zipfile.ZipFile(archive) as check:
        if check.testzip() is not None:
            raise ValueError("压缩包完整性检查未通过。")
    git("bundle", "verify", str(bundle))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = folder / f"{prefix}.sha256.txt"
    checksum.write_text(digest + "  " + archive.name + "\n", encoding="utf-8")
    print(json.dumps({"archive": str(archive), "git_bundle": str(bundle), "sha256": digest,
                      "files": len(entries), "commit": manifest["commit"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
