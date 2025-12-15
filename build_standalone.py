"""
Build script for creating standalone executables
Works on Windows, macOS, and Linux

Usage:
    python build_standalone.py

Requirements:
    pip install pyinstaller

Note: On macOS, this creates ARM-only builds by default.
      This works on all M1/M2/M3 Macs and Intel Macs via Rosetta.
"""

import os
import sys
import shutil
import platform
from pathlib import Path

# Configuration
APP_NAME = "Portfox Documentation Wrapper"
APP_VERSION = "1.0.0"
MAIN_SCRIPT = "portfox_doc_wrapper.py"
ICON_FILE = "icon.ico" if platform.system() == "Windows" else "icon.icns"

def clean_build():
    """Remove previous build artifacts"""
    print("🧹 Cleaning previous builds...")
    dirs_to_clean = ["build", "dist", "__pycache__"]
    for d in dirs_to_clean:
        if os.path.exists(d):
            shutil.rmtree(d)
    
    # Remove .spec files
    for spec in Path(".").glob("*.spec"):
        spec.unlink()
    print("✓ Cleaned!")

def create_icon():
    """Create placeholder icon if not exists"""
    if not os.path.exists(ICON_FILE):
        print(f"⚠️  No icon file found ({ICON_FILE})")
        print("   Continuing without icon...")
        return None
    return ICON_FILE

def build_executable():
    """Build the standalone executable"""
    print(f"🔨 Building {APP_NAME} for {platform.system()}...")
    
    icon = create_icon()
    
    # Ask for debug mode
    debug_mode = os.environ.get('DEBUG_BUILD', 'false').lower() == 'true'
    
    # PyInstaller command
    # Use --onedir for macOS to avoid temp extraction issues
    cmd_parts = [
        "pyinstaller",
        "--name", f'"{APP_NAME}"',
        "--windowed" if not debug_mode else "",  # Show console in debug mode
        "--onedir" if platform.system() == "Darwin" else "--onefile",  # macOS uses dir bundle
        "--clean",
    ]
    
    # Remove empty strings
    cmd_parts = [p for p in cmd_parts if p]
    
    if debug_mode:
        print("🐛 Debug mode enabled - console will be visible")
        cmd_parts.append("--debug=all")
    
    # Add icon if available
    if icon:
        cmd_parts.extend(["--icon", icon])
    
    # Platform-specific options
    if platform.system() == "Darwin":  # macOS
        cmd_parts.extend([
            "--osx-bundle-identifier", "com.portfox.docwrapper",
        ])
        
        # Default to ARM-only for Apple Silicon
        # Universal binaries require all dependencies to be universal (rare with pip)
        arch = platform.machine()  # 'arm64' or 'x86_64'
        print(f"ℹ️  Building for {arch} architecture")
        print("   (Universal binaries require Python from python.org + reinstalling all packages)")
        cmd_parts.extend(["--target-arch", arch])
    
    # Add hidden imports for PyQt6
    hidden_imports = [
        "PyQt6.QtCore",
        "PyQt6.QtGui",
        "PyQt6.QtWidgets",
        "PyQt6.sip",
        "requests",
        "reportlab",
        "reportlab.pdfbase",
        "reportlab.pdfgen",
        "reportlab.lib",
        "reportlab.platypus",
        "docx",
        "docx.oxml",
        "docx.shared",
    ]
    
    for imp in hidden_imports:
        cmd_parts.extend(["--hidden-import", imp])
    
    # Add data files for PyQt6 on macOS
    if platform.system() == "Darwin":
        cmd_parts.extend([
            "--collect-all", "PyQt6",
        ])
    
    # Add main script
    cmd_parts.append(MAIN_SCRIPT)
    
    # Build command
    cmd = " ".join(cmd_parts)
    print(f"Running: {cmd}\n")
    
    result = os.system(cmd)
    
    if result == 0:
        print("\n✅ Build successful!")
        print_output_info()
    else:
        print("\n❌ Build failed!")
        sys.exit(1)

def print_output_info():
    """Show where the executable is located"""
    dist_path = Path("dist")
    
    if platform.system() == "Darwin":
        app_path = dist_path / f"{APP_NAME}.app"
        if app_path.exists():
            print(f"\n📦 macOS App Bundle created:")
            print(f"   {app_path}")
            print(f"\n🚀 To run: open '{app_path}'")
            print(f"\n📤 To distribute:")
            print(f"   1. Zip the .app: zip -r '{APP_NAME}.zip' '{app_path}'")
            print(f"   2. Optional: Code sign for wider distribution")
    
    elif platform.system() == "Windows":
        exe_path = dist_path / f"{APP_NAME}.exe"
        if exe_path.exists():
            print(f"\n📦 Windows Executable created:")
            print(f"   {exe_path}")
            print(f"\n🚀 To run: double-click {exe_path.name}")
            print(f"\n📤 To distribute:")
            print(f"   1. Zip the .exe file")
            print(f"   2. Optional: Create installer with Inno Setup")
    
    else:  # Linux
        bin_path = dist_path / APP_NAME
        if bin_path.exists():
            print(f"\n📦 Linux Binary created:")
            print(f"   {bin_path}")
            print(f"\n🚀 To run: ./{bin_path.name}")
    
    print(f"\n📊 File size: {get_size(dist_path)}")

def get_size(path):
    """Get human-readable size"""
    total = 0
    for p in Path(path).rglob("*"):
        if p.is_file():
            total += p.stat().st_size
    
    for unit in ['B', 'KB', 'MB', 'GB']:
        if total < 1024:
            return f"{total:.2f} {unit}"
        total /= 1024
    return f"{total:.2f} TB"

def create_macos_dmg():
    """Create macOS DMG installer (optional)"""
    if platform.system() != "Darwin":
        return
    
    print("\n📀 Creating DMG installer...")
    app_path = Path("dist") / f"{APP_NAME}.app"
    dmg_path = f"{APP_NAME}-{APP_VERSION}.dmg"
    
    if not app_path.exists():
        print("   App bundle not found, skipping DMG creation")
        return
    
    cmd = f"""
    hdiutil create -volname "{APP_NAME}" \
        -srcfolder "{app_path}" \
        -ov -format UDZO \
        "{dmg_path}"
    """
    
    if os.system(cmd) == 0:
        print(f"✅ DMG created: {dmg_path}")
    else:
        print("⚠️  DMG creation failed (optional)")

def main():
    print(f"""
╔══════════════════════════════════════════════════════════╗
║  Portfox Documentation Wrapper - Build Script          ║
║  Platform: {platform.system():30s}                  ║
╚══════════════════════════════════════════════════════════╝
    """)
    
    # Check if main script exists
    if not os.path.exists(MAIN_SCRIPT):
        print(f"❌ Error: {MAIN_SCRIPT} not found!")
        sys.exit(1)
    
    # Check PyInstaller
    try:
        import PyInstaller
        print(f"✓ PyInstaller version: {PyInstaller.__version__}")
    except ImportError:
        print("❌ PyInstaller not installed!")
        print("   Run: pip install pyinstaller")
        sys.exit(1)
    
    # Build process
    clean_build()
    build_executable()
    
    # Optional: Create DMG for macOS
    if platform.system() == "Darwin":
        response = input("\n📀 Create DMG installer? (y/n): ")
        if response.lower() == 'y':
            create_macos_dmg()
    
    print("\n✅ All done! Your standalone app is ready to distribute.")

if __name__ == "__main__":
    main()
