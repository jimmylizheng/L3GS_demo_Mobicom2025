let bandwidthChart;
let latencyChart;
const MAX_DATAPOINT_X = 15;

function updateGraph(newTime, newMbps) {
  if (!bandwidthChart) return;

  let labels = bandwidthChart.data.labels;
  let data = bandwidthChart.data.datasets[0].data;

  labels.push(newTime);
  data.push(newMbps);

  if (labels.length > MAX_DATAPOINT_X) {
    labels.shift();
    data.shift();
  }

  bandwidthChart.data.labels = [...labels];
  bandwidthChart.data.datasets[0].data = [...data];

  bandwidthChart.update();
}

function updateGraphLatency(newTime, newMs) {
  if (!latencyChart) return;

  let labels = latencyChart.data.labels;
  let data = latencyChart.data.datasets[0].data;

  labels.push(newTime);
  data.push(newMs);

  if (labels.length > MAX_DATAPOINT_X) {
    labels.shift();
    data.shift();
  }

  latencyChart.data.labels = [...labels];
  latencyChart.data.datasets[0].data = [...data];

  latencyChart.update();
}

async function setupGraph() {
  if (bandwidthChart) {
    console.log("Chart is already init-ed");
    return;
  }
  // If bandwidth is not available yet, don't do anything

  const ctx = document.getElementById("bandwidthChart");

  bandwidthChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: bandwidthTracesTime,

      datasets: [
        {
          label: "Bandwidth (Mb/s)",
          data: bandwidthTracesMbps,
          borderWidth: 1,
        },
      ],
    },
    options: {
      animation: {
        duration: 500, // Adjust speed of the animation
        easing: "linear",
        onProgress: function (animation) {
          const chart = animation.chart;
          chart.options.scales.x.ticks.display = false; // Hide tick updates during animation
        },
      },
      scales: {
        y: {
          beginAtZero: true,
        },
        x: {
          display: false,
        },
      },
    },
  });
  const lt_ctx = document.getElementById("latencyChart");

  // latencyChart = new Chart(lt_ctx, {
  //   type: "line",
  //   data: {
  //     labels: latencyTracesTime,

  //     datasets: [
  //       {
  //         label: "Latency (ms)",
  //         data: latencyTracesMs,
  //         borderWidth: 1,
  //       },
  //     ],
  //   },
  //   options: {
  //     animation: {
  //       duration: 500, // Adjust speed of the animation
  //       easing: "linear",
  //       onProgress: function (animation) {
  //         const chart = animation.chart;
  //         chart.options.scales.x.ticks.display = false; // Hide tick updates during animation
  //       },
  //     },
  //     scales: {
  //       y: {
  //         beginAtZero: true,
  //       },
  //       x: {
  //         display: false,
  //       },
  //     },
  //   },
  // });
}
