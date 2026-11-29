/** Texts of the shell (sidebar, shared UI parts). Keep en and nl in the same shape; nl is checked against en. */
const en = {
  nav: { dashboard: "Dashboard", insights: "Insights", settings: "Settings" },
  snapAdd: "Snap & Add",
  addItem: "Add item",
  openMenu: "Open menu",
  closeMenu: "Close menu",
  filters: "Filters",
};

const nl: typeof en = {
  nav: { dashboard: "Dashboard", insights: "Inzichten", settings: "Instellingen" },
  snapAdd: "Snap & toevoegen",
  addItem: "Item toevoegen",
  openMenu: "Menu openen",
  closeMenu: "Menu sluiten",
  filters: "Filters",
};

const shell = { en, nl };
export default shell;
