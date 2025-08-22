import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns

# Generate many samples of the wait_time expression
n = 100000
samples = [max(7, 20 + sum(np.random.normal(0, 3) for _ in range(10)) / 10 + np.random.uniform(-5, 5)) for _ in range(n)]

# Plot density as a line
plt.figure(figsize=(10, 5))
sns.kdeplot(samples, bw_adjust=0.5, color='blue', linewidth=2)
plt.title("Distribution of wait_time = max(5, gauss(20,3) + uniform(-2,2))")
plt.xlabel("wait_time")
plt.ylabel("Density")
plt.grid(True, linestyle="--", alpha=0.5)
plt.savefig("wait_time_distribution.png")