import common from "./common";
import shell from "./shell";
import dashboard from "./dashboard";
import category from "./category";
import insights from "./insights";
import item from "./item";
import snap from "./snap";
import settings from "./settings";

/** One entry per area; each area file owns its texts (see lib/i18n.ts). */
export const messages = { common, shell, dashboard, category, insights, item, snap, settings };
