"""Render the PDU frame structure as a byte-aligned field diagram."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

fields = [
    ("Type", 1, "#4C78A8"),
    ("Seq", 2, "#72B7B2"),
    ("Ack", 2, "#54A24B"),
    ("DataLen", 2, "#F58518"),
    ("Data (0..4096 bytes)", 10, "#B279A2"),
    ("Checksum\n(CRC-CCITT)", 2, "#E45756"),
]

total_units = sum(w for _, w, _ in fields)
fig, ax = plt.subplots(figsize=(12, 2.6))

offset_labels = {
    "Type": "byte 0",
    "Seq": "bytes 1-2",
    "Ack": "bytes 3-4",
    "DataLen": "bytes 5-6",
    "Data (0..4096 bytes)": "bytes 7 .. 7+N-1",
    "Checksum\n(CRC-CCITT)": "bytes 7+N, 8+N",
}

x = 0
for name, width, color in fields:
    ax.add_patch(mpatches.Rectangle((x, 0), width, 1, facecolor=color, edgecolor="black", linewidth=1.2))
    ax.text(x + width / 2, 0.5, name, ha="center", va="center", fontsize=10,
            color="white", fontweight="bold", wrap=True)
    ax.text(x + width / 2, -0.25, offset_labels[name], ha="center", va="center", fontsize=8.5, color="#333333")
    x += width

ax.set_xlim(-0.3, total_units + 0.3)
ax.set_ylim(-0.6, 1.3)
ax.axis("off")
ax.set_title("GBN PDU frame layout  (7-byte header + up to 4096 B data + 2-byte CRC-CCITT trailer)\n"
              "all multi-byte fields are big-endian (network byte order)", fontsize=11)

fig.tight_layout()
fig.savefig("frame_structure.png", dpi=170)
print("wrote frame_structure.png")
