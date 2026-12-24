import { mountVueIsland } from "@framework/ui/island";

import VATFilings from "./VATFilings.vue";

export const mount = (el, context) => mountVueIsland(el, { ...context, component: VATFilings });
