# ==========================================
# Windows Build Script (build.bat)
# ==========================================
@echo off
echo ========================================
echo Portfox Documentation Wrapper - Build
echo ========================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found!
    echo Please install Python 3.8+ from python.org
    pause
    exit /b 1
)

echo [1/3] Installing dependencies...
pip install -r requirements.txt
pip install pyinstaller

echo.
echo [2/3] Building executable...
python build_standalone.py

echo.
echo [3/3] Done!
echo.
echo Your executable is in the 'dist' folder
pause

# ==========================================
# macOS/Linux Build Script (build.sh)
# ==========================================
#!/bin/bash

echo "========================================"
echo "Portfox Documentation Wrapper - Build"
echo "========================================"
echo

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python not found!"
    echo "Please install Python 3.8+ from python.org"
    exit 1
fi

# Check pip
if ! command -v pip3 &> /dev/null; then
    echo "ERROR: pip not found!"
    exit 1
fi

echo "[1/3] Installing dependencies..."
pip3 install -r requirements.txt
pip3 install pyinstaller

echo
echo "[2/3] Building executable..."
python3 build_standalone.py

echo
echo "[3/3] Done!"
echo
echo "Your executable is in the 'dist' folder"

# Make it executable on Linux/Mac
if [ -d "dist" ]; then
    chmod +x "dist/Portfox Documentation Wrapper" 2>/dev/null || true
    chmod +x "dist/Portfox Documentation Wrapper.app/Contents/MacOS/"* 2>/dev/null || true
fi

echo
echo "Press Enter to continue..."
read

# ==========================================
# Complete Package Script (package.sh)
# For creating distribution-ready packages
# ==========================================
#!/bin/bash

APP_NAME="Portfox Documentation Wrapper"
VERSION="1.0.0"
PLATFORM=$(uname -s)

echo "Creating distribution package for $PLATFORM..."

case "$PLATFORM" in
    Darwin)
        # macOS
        if [ -d "dist/$APP_NAME.app" ]; then
            echo "Creating DMG..."
            hdiutil create -volname "$APP_NAME" \
                -srcfolder "dist/$APP_NAME.app" \
                -ov -format UDZO \
                "$APP_NAME-$VERSION-macOS.dmg"
            echo "✓ Created: $APP_NAME-$VERSION-macOS.dmg"
        fi
        ;;
    
    Linux)
        # Linux
        if [ -f "dist/$APP_NAME" ]; then
            echo "Creating tar.gz..."
            tar -czf "$APP_NAME-$VERSION-Linux.tar.gz" \
                -C dist "$APP_NAME"
            echo "✓ Created: $APP_NAME-$VERSION-Linux.tar.gz"
        fi
        ;;
    
    MINGW*|MSYS*|CYGWIN*)
        # Windows (in Git Bash)
        if [ -f "dist/$APP_NAME.exe" ]; then
            echo "Creating ZIP..."
            cd dist
            zip "../$APP_NAME-$VERSION-Windows.zip" "$APP_NAME.exe"
            cd ..
            echo "✓ Created: $APP_NAME-$VERSION-Windows.zip"
        fi
        ;;
esac

echo "Package creation complete!"
