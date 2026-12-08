const hoursForm = document.querySelector(".cafe-hours");

if (hoursForm) {
  const rows = Array.from(hoursForm.querySelectorAll(".cafe-hours-row"), row => {
    const status = row.querySelector("select");
    const times = Array.from(row.querySelectorAll('input[type="time"]'));

    function updateTimes() {
      const open = status.value === "open";
      for (const time of times) {
        time.disabled = !open;
        time.required = open;
      }
    }

    status.value = times.some(time => time.value || time.getAttribute("value")) ? "open" : "closed";
    status.closest("label").hidden = false;
    status.addEventListener("change", updateTimes);
    updateTimes();
    return { status, times, updateTimes };
  });

  const [monday, ...days] = rows;
  const tools = hoursForm.querySelector(".cafe-hours-tools");
  const feedback = tools.querySelector("[data-copy-status]");
  hoursForm.querySelector(".cafe-hours-columns").hidden = false;
  if (rows.length === 7) {
    tools.hidden = false;
    tools.querySelector("[data-copy-weekdays]").addEventListener("click", () => {
      if (!monday.times.every(time => time.reportValidity())) return;
      for (const day of days.slice(0, 4)) {
        day.status.value = monday.status.value;
        day.times.forEach((time, index) => {
          time.value = monday.status.value === "open" ? monday.times[index].value : "";
        });
        day.updateTimes();
      }
      feedback.textContent = "Monday’s schedule copied to Tuesday–Friday.";
    });
  }
}
