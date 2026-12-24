#!/usr/bin/env python3
"""
Test script to validate the unified Fyvio project structure
"""
import os
import sys
from pathlib import Path

def check_file_exists(file_path, description):
    """Check if a file exists and print status"""
    if os.path.exists(file_path):
        print(f"✅ {description}: {file_path}")
        return True
    else:
        print(f"❌ {description}: {file_path} - NOT FOUND")
        return False

def check_directory_exists(dir_path, description):
    """Check if a directory exists and print status"""
    if os.path.isdir(dir_path):
        print(f"✅ {description}: {dir_path}")
        return True
    else:
        print(f"❌ {description}: {dir_path} - NOT FOUND")
        return False

def main():
    """Main validation function"""
    print("🔍 Validating Fyvio Unified Project Structure")
    print("=" * 50)
    
    # Check root directory
    root_dir = Path(__file__).parent
    print(f"📁 Project root: {root_dir}")
    
    # Check main configuration files
    config_files = [
        ("package.json", "Root package.json"),
        ("requirements.txt", "Python requirements"),
        ("Dockerfile", "Docker configuration"),
        ("render.yaml", "Render deployment config"),
        ("config.env.example", "Environment configuration template"),
        (".gitignore", "Git ignore file"),
        (".dockerignore", "Docker ignore file"),
        ("README.md", "Documentation"),
    ]
    
    print("\n📋 Configuration Files:")
    all_config_ok = True
    for file_name, description in config_files:
        if not check_file_exists(root_dir / file_name, description):
            all_config_ok = False
    
    # Check frontend structure
    print("\n🎨 Frontend Structure:")
    frontend_dir = root_dir / "frontend"
    frontend_ok = check_directory_exists(frontend_dir, "Frontend directory")
    
    if frontend_ok:
        frontend_files = [
            ("package.json", "Frontend package.json"),
            ("vite.config.js", "Vite configuration"),
            ("index.html", "Main HTML file"),
            ("src/main.jsx", "React entry point"),
            ("src/App.jsx", "Main App component"),
            ("src/siteConfig.js", "Site name / Telegram defaults"),
        ]
        
        for file_name, description in frontend_files:
            if not check_file_exists(frontend_dir / file_name, description):
                frontend_ok = False
    
    # Check backend structure
    print("\n⚙️ Backend Structure:")
    backend_dir = root_dir / "backend"
    backend_ok = check_directory_exists(backend_dir, "Backend directory")
    
    if backend_ok:
        backend_files = [
            ("config.py", "Backend configuration"),
            ("fastapi/main.py", "Main FastAPI application"),
            ("fastapi/auth.py", "Login (reCAPTCHA) routes"),
            ("fastapi/site.py", "Site config route (bot username)"),
            ("helper/__init__.py", "Helper package"),
            ("helper/bot_commands.py", "Bot command menu"),
            ("helper/database.py", "Database helper"),
            ("helper/tmdb.py", "TMDB client"),
            ("helper/log_channel.py", "Telegram log channel"),
            ("helper/default_id.py", "/set default TMDB link"),
            ("helper/headers.py", "Download header helper"),
            ("helper/metadata.py", "Movie / series lookup"),
            ("pyrofork/__init__.py", "Pyrofork module"),
            ("pyrofork/plugins/start.py", "Telegram bot plugin"),
        ]
        
        for file_name, description in backend_files:
            if not check_file_exists(backend_dir / file_name, description):
                backend_ok = False
    
    # Built frontend (informational: the Docker image builds it)
    print("\n📦 Built frontend (optional locally):")
    static_dir = root_dir / "static"
    dist_dir = root_dir / "frontend" / "dist"
    if (static_dir / "index.html").exists() or (dist_dir / "index.html").exists():
        print("✅ Frontend build found")
    else:
        print("ℹ️  No frontend build yet (run `npm run build-frontend`; Docker does this automatically)")

    # Secrets must never be committed
    print("\n🔐 Secrets check:")
    secrets_ok = True
    for secret_file in (".env", "config.env"):
        if (root_dir / secret_file).exists():
            print(f"⚠️  {secret_file} exists - make sure it is git-ignored and was never pushed")
            secrets_ok = False
    if secrets_ok:
        print("✅ No local secret files in the project folder")

    # Overall status
    print("\n" + "=" * 50)
    print("📊 Overall Status:")
    
    if all_config_ok and frontend_ok and backend_ok:
        print("✅ All critical files and directories are present!")
        print("🚀 Project is ready for deployment to Render")
        return 0
    else:
        print("❌ Some files or directories are missing")
        print("⚠️ Please check the issues above before deploying")
        return 1

if __name__ == "__main__":
    sys.exit(main())