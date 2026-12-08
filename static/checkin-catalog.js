const cafeSelect = document.querySelector("#id_cafe");
const catalogSelect = document.querySelector("#id_catalog_item");

const manualField = document.querySelector("[data-manual-drink]");

if (cafeSelect && catalogSelect && manualField) {
  const other = catalogSelect.options[0];
  const options = Array.from(catalogSelect.options).slice(1);
  const manualInput = manualField.querySelector("input");

  function refreshManualField() {
    const useManualDrink = catalogSelect.value === "";
    manualField.hidden = !useManualDrink;
    manualInput.disabled = !useManualDrink;
  }

  function refreshCatalog() {
    const selected = catalogSelect.value;
    const available = options.filter(option => option.dataset.cafe === cafeSelect.value);
    catalogSelect.replaceChildren(other, ...available);
    catalogSelect.value = available.some(option => option.value === selected) ? selected : "";
    refreshManualField();
  }

  cafeSelect.addEventListener("change", refreshCatalog);
  catalogSelect.addEventListener("change", refreshManualField);
  refreshCatalog();
}
