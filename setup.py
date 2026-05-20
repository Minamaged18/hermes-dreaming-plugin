from setuptools import setup, find_packages

setup(
    name="hermes-dreaming-plugin",
    version="1.0.0",
    description="🌙 Dreaming — Automatic Background Memory Consolidation for Hermes Agent",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",
    author="Mina Maged",
    license="MIT",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    python_requires=">=3.11",
    install_requires=[],
    entry_points={
        "hermes.plugins": [
            "dreaming=dreaming:register_cli",
        ],
    },
)
