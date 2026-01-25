"""


Setup script for the acai package.
"""

from setuptools import setup, find_packages

setup(
    name="acai",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "opencv-python",
        "numpy",
        "python-osc",
    ],
    entry_points={
        "console_scripts": [
            "acai=acai.cli:main",
        ],
    },
)