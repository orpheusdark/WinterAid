"""Create a source-only CloudShell upload, including uncommitted project files."""
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[1]
target = root / 'artifacts' / 'winteraid-cloudshell.zip'
target.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as bundle:
    for directory in ('backend', 'frontend', 'infrastructure', 'scripts'):
        for path in (root / directory).rglob('*'):
            relative = path.relative_to(root)
            if any(part in {'node_modules', 'dist', '__pycache__', '.venv'} for part in relative.parts): continue
            if path.name.startswith('.env') and path.name != '.env.example': continue
            if path.is_file(): bundle.write(path, Path('WinterAid') / relative)
    for name in ('amplify.yml', '.gitignore'):
        bundle.write(root / name, 'WinterAid/' + name)
print(target)
