"""Generate the Salesa graph visualization image.

This module imports the compiled graph from chat_engine.langgraph and generates
a visual representation (PNG image) of the workflow, saved in this directory.

The actual graph is stored in chat_engine.langgraph, not here.
This folder only holds the visualization output.

Run this file to regenerate the graph image:
    python -m chat_engine.graph.salesa
"""

import os
from pathlib import Path

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.join(_THIS_DIR, "..", "..")

import sys
sys.path.insert(0, _ROOT_DIR)

from chat_engine import build_graph


def generate_graph_image():
    """Generate salesa_graph.png from the compiled LangGraph."""
    
    graph = build_graph()
    
    # Get the directory where this file lives
    output_dir = Path(__file__).parent
    output_path = output_dir / "salesa_graph.png"
    
    # Generate the PNG
    try:
        png_data = graph.get_graph().draw_mermaid_png()
        with open(output_path, "wb") as f:
            f.write(png_data)
        print(f"✓ Graph visualization saved to: {output_path}")
    except Exception as e:
        print(f"✗ Failed to generate graph image: {e}")
        print("  Make sure you have graphviz installed: pip install pygraphviz")


if __name__ == "__main__":
    generate_graph_image()