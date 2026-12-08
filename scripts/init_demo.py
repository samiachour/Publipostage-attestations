from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.create_demo_assets import create_demo_excel, ensure_demo_templates


if __name__ == "__main__":
    excel_path = create_demo_excel()
    ensure_demo_templates()
    print(excel_path)
