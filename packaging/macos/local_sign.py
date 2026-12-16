"""Build ClickDoc with a persistent, machine-local signing identity."""

import argparse
import hashlib
import plistlib
import re
import ssl
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

BUNDLE_ID = "io.github.heynickhu.clickdoc.local"
CERT_NAME = "clickdoc Local Code Signing"
KEYCHAIN = Path.home() / "Library/Keychains/login.keychain-db"
ROOT = Path(__file__).resolve().parents[2]
BUILT = ROOT / "build/local/ClickDoc.app"
INSTALLED = Path.home() / "Applications" / BUILT.name
SECURITY = "/usr/bin/security"
CODESIGN = "/usr/bin/codesign"
OPENSSL = "/usr/bin/openssl"


def fingerprint():
    output = subprocess.check_output(
        [SECURITY, "find-certificate", "-a", "-Z", "-c", CERT_NAME, KEYCHAIN], text=True
    )
    hashes = re.findall(r"^SHA-1 hash: ([0-9A-Fa-f]{40})$", output, re.MULTILINE)
    if len(hashes) > 1 or (output.strip() and not hashes):
        raise SystemExit("无法唯一识别 ClickDoc 签名证书，请检查登录钥匙串。")
    return hashes[0].upper() if hashes else None


def installed_app():
    # A case-sensitive volume may still have the pre-rebrand bundle.
    legacy = INSTALLED.with_name("clickdoc.app")
    if not INSTALLED.exists() and not INSTALLED.is_symlink() and legacy.exists():
        return legacy
    return INSTALLED


def initialize():
    existing = fingerprint()
    if existing:
        check_previous(existing)
        print(f"复用已有证书 {existing}")
        return existing
    installed = installed_app()
    if installed.exists() and bundle_id(installed) == BUNDLE_ID:
        raise SystemExit("已安装的 ClickDoc 缺少原证书，停止创建以免改变签名身份。")
    # Keep the private key in memory and pass it to Security.framework over a pipe.
    pem = subprocess.check_output(
        [
            OPENSSL,
            "req",
            "-x509",
            "-newkey",
            "rsa:3072",
            "-nodes",
            "-sha256",
            "-days",
            "3650",
            "-subj",
            f"/CN={CERT_NAME}",
            "-addext",
            "basicConstraints=critical,CA:FALSE",
            "-addext",
            "keyUsage=critical,digitalSignature",
            "-addext",
            "extendedKeyUsage=critical,codeSigning",
            "-keyout",
            "/dev/stdout",
            "-out",
            "/dev/stdout",
        ]
    )
    key, separator, body = pem.partition(b"-----BEGIN CERTIFICATE-----")
    cert = separator + body
    der = ssl.PEM_cert_to_DER_cert(cert.decode())
    expected = hashlib.sha1(der).hexdigest().upper()
    with TemporaryDirectory() as directory:
        public = Path(directory) / "cert.der"
        public.write_bytes(der)
        private = subprocess.check_output([OPENSSL, "rsa", "-outform", "DER"], input=key)
        subprocess.run(
            [
                "/usr/bin/swift",
                "-suppress-warnings",
                Path(__file__).with_name("import_signer.swift"),
                KEYCHAIN,
                public,
                CERT_NAME,
            ],
            input=private,
            check=True,
        )
    if fingerprint() != expected:
        raise SystemExit("签名证书指纹核验失败。")
    print(f"已创建本机签名证书 {expected}")
    return expected


def requirement(identity):
    return f'identifier "{BUNDLE_ID}" and certificate leaf = H"{identity.lower()}"'


def verify(app, identity):
    subprocess.run(
        [CODESIGN, "--verify", "--deep", "--strict", "-R=" + requirement(identity), app],
        check=True,
    )
    output = subprocess.check_output(
        [CODESIGN, "-d", "-r-", app], stderr=subprocess.STDOUT, text=True
    )
    if "designated => " + requirement(identity) not in output.splitlines():
        raise SystemExit(f"{app} 的指定要求与本机证书不符。")


def sign(app, identity):
    subprocess.run(
        [
            CODESIGN,
            "--force",
            "--timestamp=none",
            "--keychain",
            KEYCHAIN,
            "--sign",
            identity,
            "--identifier",
            BUNDLE_ID,
            "--requirements",
            "=designated => " + requirement(identity),
            app,
        ],
        check=True,
    )
    verify(app, identity)


def bundle_id(path):
    with (path / "Contents/Info.plist").open("rb") as stream:
        return plistlib.load(stream)["CFBundleIdentifier"]


def check_previous(identity):
    if not identity:
        raise SystemExit("未找到固定签名证书。首次使用请执行 local_sign.py init。")
    installed = installed_app()
    if installed.is_symlink():
        raise SystemExit("ClickDoc 安装路径为符号链接，未修改。")
    if installed.exists():
        if bundle_id(installed) != BUNDLE_ID:
            raise SystemExit("目标路径已有其他签名渠道的应用，请先备份并移走原版。")
        verify(installed, identity)
    return identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "check", "sign", "verify"])
    args = parser.parse_args()
    if args.action == "init":
        initialize()
        return
    identity = check_previous(fingerprint())
    if args.action == "check":
        return
    if bundle_id(BUILT) != BUNDLE_ID:
        raise SystemExit("应用标识与本机试用版不符。")
    if args.action == "sign":
        sign(BUILT, identity)
    else:
        verify(BUILT, identity)
    print(f"已验证本机签名 {identity}")


if __name__ == "__main__":
    main()
