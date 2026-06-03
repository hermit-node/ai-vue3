Set-Location "$PSScriptRoot\..\frontend"
corepack enable
pnpm install
pnpm build

Set-Location "$PSScriptRoot\..\backend"
if (!(Test-Path ".venv")) {
  python -m venv .venv
}
. ".\.venv\Scripts\Activate.ps1"
pip install -r requirements.txt
python app.py
