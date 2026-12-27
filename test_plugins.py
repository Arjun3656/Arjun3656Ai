"""Test script to verify all plugins load correctly."""
import sys
import importlib.util
from pathlib import Path

PLUGINS_DIR = Path(r"F:\Mark-LV-main\Mark-LV-main\plugins")

# Track results
results = []

# Get all .py files, skip __init__.py and files starting with _
plugin_files = sorted(PLUGINS_DIR.glob("*.py"))
plugin_files = [p for p in plugin_files if not p.name.startswith("_")]

print(f"Testing {len(plugin_files)} plugin files...\n")
print("=" * 70)

for path in plugin_files:
    print(f"\nTesting: {path.name}")
    print("-" * 50)

    module_name = f"plugins.{path.stem}"
    try:
        # Create spec and load module
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise ImportError("could not build import spec")

        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)

        # Check for PLUGIN dict
        plugin_meta = getattr(module, "PLUGIN", None)
        if not isinstance(plugin_meta, dict):
            results.append((path.name, False, "Missing PLUGIN dict constant"))
            print(f"  FAIL: Missing PLUGIN dict")
            continue

        # Check required fields
        name = plugin_meta.get("name")
        if not name or not isinstance(name, str):
            results.append((path.name, False, "PLUGIN['name'] missing or invalid"))
            print(f"  FAIL: PLUGIN['name'] missing or invalid")
            continue

        description = plugin_meta.get("description")
        if not description or not isinstance(description, str):
            results.append((path.name, False, "PLUGIN['description'] missing or empty"))
            print(f"  FAIL: PLUGIN['description'] missing or empty")
            continue

        # Check for run function
        run_fn = getattr(module, "run", None)
        if not callable(run_fn):
            results.append((path.name, False, "Missing callable run() function"))
            print(f"  FAIL: Missing run() function")
            continue

        # Check parameters
        parameters = plugin_meta.get("parameters", {})
        if not isinstance(parameters, dict) or parameters.get("type") != "OBJECT":
            results.append((path.name, False, "PLUGIN['parameters'] must be dict with type='OBJECT'"))
            print(f"  FAIL: Invalid parameters structure")
            continue

        results.append((path.name, True, ""))
        print(f"  OK: {name}")

    except Exception as e:
        error_msg = str(e)
        results.append((path.name, False, error_msg))
        print(f"  FAIL: Import error - {error_msg}")
        import traceback
        traceback.print_exc()

print("\n" + "=" * 70)
print("\nSUMMARY")
print("=" * 70)

success = [r for r in results if r[1]]
failed = [r for r in results if not r[1]]

print(f"\nLoaded successfully: {len(success)}")
for name, ok, err in success:
    print(f"  + {name}")

print(f"\nFailed to load: {len(failed)}")
for name, ok, err in failed:
    print(f"  - {name}: {err}")
