from pathlib import Path

from setuptools import find_packages, setup


ROOT = Path(__file__).resolve().parent
README = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").exists() else ""

setup(
    name="multimodal-sequence",
    version="0.1.0",
    description="A lightweight package for managing multimodal sequences and converting datasets into LLM-friendly formats.",
    long_description=README,
    long_description_content_type="text/markdown",
    author="OpenAI",
    packages=find_packages(exclude=("tests", "examples")),
    include_package_data=True,
    install_requires=["requests"],
    python_requires=">=3.9",
)
