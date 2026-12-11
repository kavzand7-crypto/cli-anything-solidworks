"""pip-installable setup for cli-anything-solidworks (PEP 420 namespace)."""
from setuptools import find_namespace_packages, setup

setup(
    name="cli-anything-solidworks",
    version="1.0.0",
    description="Operate SOLIDWORKS 2019 from the command line / REPL via the COM API",
    long_description="CLI harness (HKUDS CLI-Anything methodology) for SOLIDWORKS. "
                     "Requires a licensed SOLIDWORKS installation on Windows.",
    packages=find_namespace_packages(),
    package_data={
        "cli_anything.solidworks": ["skills/*.md", "README.md"],
    },
    install_requires=[
        "click>=8",
        "prompt-toolkit",
        "pywin32; sys_platform=='win32'",
    ],
    entry_points={
        "console_scripts": [
            "cli-anything-solidworks=cli_anything.solidworks.solidworks_cli:main",
        ],
    },
    python_requires=">=3.9",
)
