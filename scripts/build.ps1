# Build a single-file photocull binary with Nuitka (Windows).
# Usage: pwsh scripts/build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

uv sync --extra build

uv run nuitka `
  --standalone `
  --onefile `
  "--onefile-tempdir-spec={CACHE_DIR}/photocull/{VERSION}" `
  --assume-yes-for-downloads `
  --output-dir=dist `
  --output-filename=photocull.exe `
  --include-package=photocull `
  --include-package=pillow_heif `
  --include-package=cv2 `
  --nofollow-import-to=unittest,pydoc,doctest,test,setuptools,pip,pkg_resources `
  --python-flag=no_site,no_asserts,no_docstrings `
  --company-name=Tao `
  --product-name=photocull `
  --file-version=0.1.0 `
  --product-version=0.1.0 `
  --remove-output `
  src/photocull/__main__.py

Get-ChildItem dist | Format-Table Name, Length
