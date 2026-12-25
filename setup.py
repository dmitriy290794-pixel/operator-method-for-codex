"""Legacy editable-install fallback for the Python 3.9 system toolchain."""

from setuptools import find_packages, setup


setup(
    name="operator-method",
    version="0.1.0",
    description="A local-first, human-governed decision cycle for working with AI",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    python_requires=">=3.9",
    install_requires=[],
    entry_points={"console_scripts": ["operator-method=operator_method.cli:entrypoint"]},
)
