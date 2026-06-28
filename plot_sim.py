import numpy as np
import matplotlib.pyplot as plt

# --- Transient ---
d = np.loadtxt("tran.txt")
t_ns = d[:, 0] * 1e9

fig, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
axes[0].plot(t_ns, d[:, 1], label="VOUT")
axes[0].set_ylabel("Voltage (V)")
axes[0].set_title("Transient — 10 MHz output")
axes[0].legend()
axes[0].grid(True)

axes[1].plot(t_ns, d[:, 3], label="IOUTA (V across 25Ω)", alpha=0.7)
axes[1].plot(t_ns, d[:, 5], label="IOUTB (V across 25Ω)", alpha=0.7)
axes[1].set_ylabel("Voltage (V)")
axes[1].set_xlabel("Time (ns)")
axes[1].legend()
axes[1].grid(True)

plt.tight_layout()
plt.savefig("tran.png", dpi=150)
print("Saved tran.png")

# --- AC ---
d = np.loadtxt("ac.txt")
fig, ax = plt.subplots(figsize=(10, 4))
ax.semilogx(d[:, 0], d[:, 1])
ax.set_xlabel("Frequency (Hz)")
ax.set_ylabel("Gain (dB)")
ax.set_title("AC frequency response")
ax.grid(True, which="both")
plt.tight_layout()
plt.savefig("ac.png", dpi=150)
print("Saved ac.png")

plt.show()
