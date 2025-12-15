"""Setup configuration for standalone browser package."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="standalone-browser",
    version="1.0.0",
    author="Web Browser Engineering",
    author_email="",
    description="A fully-functional standalone web browser implementation",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://browser.engineering",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Education",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.9",
    install_requires=[
        "dukpy>=0.3.0",
        "skia-python>=87.0",
        "PySDL2>=0.9.0",
        "PyOpenGL>=3.1.0",
    ],
    include_package_data=True,
    package_data={
        "standalone_browser": [
            "assets/*.js",
            "assets/*.css",
            "assets/*.png",
        ],
    },
    entry_points={
        "console_scripts": [
            "standalone-browser=standalone_browser.__main__:main",
        ],
    },
)
