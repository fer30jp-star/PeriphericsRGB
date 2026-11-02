from setuptools import setup, find_packages

setup(
    name="omnirgb",
    version="1.0.0",
    description="Universal Linux Keyboard & Mouse RGB Controller and Hardware Hub",
    author="Fernando & Antigravity",
    packages=find_packages(),
    install_requires=[
        "PySide6>=6.5.0",
        "sounddevice>=0.4.0",
    ],
    entry_points={
        "console_scripts": [
            "omnirgb=omnirgb.cli.main:main",
            "omnirgb-gui=omnirgb.gui.app:run_gui",
        ],
    },
    python_requires=">=3.8",
)
