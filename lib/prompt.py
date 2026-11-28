"""Render a prompt template: prompt.py NAME KEY=VALUE..."""
import sys

from common import DATA, REPO


def render(name, variables):
    text = (REPO / "prompts" / f"{name}.md").read_text()
    values = {"ABOUT": (REPO / "prompts" / "_about.md").read_text().strip(), "DATA": str(DATA)}
    values.update(variables)
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    return text


if __name__ == "__main__":
    print(render(sys.argv[1], dict(a.split("=", 1) for a in sys.argv[2:])))
