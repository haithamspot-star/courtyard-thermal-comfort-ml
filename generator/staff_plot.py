"""Plan drawings of Teaching Staff Housing courtyard designs (matplotlib).
draw(ax, g) draws one generated design; used by the explainer figures."""
import matplotlib.patches as mp

COL = {"apron": "#cfcac0", "parking": "#5b5b5b", "water": "#4aa3df", "grass": "#8cc66d", "paving": "#e8dcc0"}


def draw(ax, g, title=None, layers=("ground", "canopy", "trees"), show_blocks=True):
    if "ground" in layers:
        for x, y, k in g["cells"]:
            ax.add_patch(mp.Rectangle((x - 0.5, y - 0.5), 1, 1, color=COL[k], lw=0))
    if "canopy" in layers:
        for x, y, k in g["canopies"]:
            ax.add_patch(mp.Rectangle((x - 0.5, y - 0.5), 1, 1, color="#7a4fb0" if k == "parking" else "#c48a2c",
                                      alpha=0.55, lw=0))
    if "trees" in layers:
        for x, y, r in g["trees"]:
            ax.add_patch(mp.Circle((x, y), r, color="#2e7d32", alpha=0.75, lw=0))
    if show_blocks:
        for b in g["blocks"]:
            ax.add_patch(mp.Polygon(b, closed=True, fc="#9e9e9e", ec="#424242", lw=0.8))
    ax.set_aspect("equal")
    ax.set_xlim(110, 304); ax.set_ylim(64, 226)
    ax.axis("off")
    if title:
        ax.set_title(title, fontsize=8)
