// @ts-nocheck
import { MelodiRouter } from '/static/base/melodiJS/index.js';

const EmptyView = { template: '<div></div>' };

export const router = new MelodiRouter({
  mode: 'hash',
  routes: [
    { path: '/', name: 'tr-root', component: EmptyView },
    { path: '/transactions', name: 'tr-transactions', component: EmptyView },
    { path: '/journals', name: 'tr-journals', component: EmptyView },
    { path: '*', name: 'tr-fallback', component: EmptyView },
  ],
});
