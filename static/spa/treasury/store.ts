// @ts-nocheck
import { MelodiStore } from '/static/base/melodiJS/index.js';

const API_BASE = '/api/melodi_treasury';

function unwrapData(res: any, fallback: any = []): any {
  if (!res) return fallback;
  if (typeof res === 'object' && 'data' in res && res.data !== undefined) return res.data;
  return res;
}

function extractError(err: any, fallback: string): string {
  return err?.data?.error?.message || err?.response?.error?.message || err?.message || fallback;
}

export const store = new MelodiStore({
  state: {
    activeTab: 'transactions', // transactions | journals
    stats: {
      journals_count: 0,
      transactions_count: 0,
      total_balance: '0.00',
      total_inflows: '0.00',
      total_outflows: '0.00',
      unreconciled_count: 0,
    },
    journals: [] as any[],
    transactions: [] as any[],
    totalTransactions: 0,
    txPage: 1,
    txPerPage: 20,
    search: '',
    journalFilter: '',
    typeFilter: '',
    sourceFilter: '',
    loading: false,
    saving: false,
    seeding: false,
    error: null as string | null,
  },

  mutations: {
    SET_TAB(state, tab: string) {
      state.activeTab = tab === 'journals' ? 'journals' : 'transactions';
    },
    SET_STATS(state, stats: any) {
      state.stats = {
        journals_count: Number(stats?.journals ?? stats?.journals_count ?? 0),
        transactions_count: Number(stats?.transactions ?? stats?.transactions_count ?? 0),
        total_balance: String(stats?.total_balance ?? '0.00'),
        total_inflows: String(stats?.total_inflow ?? stats?.total_inflows ?? '0.00'),
        total_outflows: String(stats?.total_outflow ?? stats?.total_outflows ?? '0.00'),
        unreconciled_count: Number(stats?.unreconciled_count ?? 0),
      };
    },
    SET_JOURNALS(state, items: any[]) {
      state.journals = Array.isArray(items) ? items : [];
    },
    SET_TRANSACTIONS(state, { items, total }: { items: any[]; total: number }) {
      state.transactions = Array.isArray(items) ? items : [];
      state.totalTransactions = Number(total ?? state.transactions.length);
    },
    SET_TX_PAGE(state, page: number) {
      state.txPage = Math.max(1, Number(page) || 1);
    },
    SET_TX_PER_PAGE(state, perPage: number) {
      state.txPerPage = Math.max(1, Number(perPage) || 20);
      state.txPage = 1;
    },
    SET_SEARCH(state, val: string) {
      state.search = val || '';
      state.txPage = 1;
    },
    SET_JOURNAL_FILTER(state, val: string) {
      state.journalFilter = val || '';
      state.txPage = 1;
    },
    SET_TYPE_FILTER(state, val: string) {
      state.typeFilter = val || '';
      state.txPage = 1;
    },
    SET_SOURCE_FILTER(state, val: string) {
      state.sourceFilter = val || '';
      state.txPage = 1;
    },
    SET_LOADING(state, flag: boolean) {
      state.loading = Boolean(flag);
    },
    SET_SAVING(state, flag: boolean) {
      state.saving = Boolean(flag);
    },
    SET_SEEDING(state, flag: boolean) {
      state.seeding = Boolean(flag);
    },
    SET_ERROR(state, err: string | null) {
      state.error = err;
    },
  },

  actions: {
    async fetchAll({ state, commit }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return;
      commit('SET_LOADING', true);
      commit('SET_ERROR', null);
      try {
        const perPage = Math.max(1, Number(state.txPerPage) || 20);
        const page = Math.max(1, Number(state.txPage) || 1);
        const params = new URLSearchParams({
          limit: String(perPage),
          offset: String((page - 1) * perPage),
        });
        if (state.search.trim()) params.set('search', state.search.trim());
        if (state.journalFilter) params.set('journal_id', state.journalFilter);
        if (state.typeFilter) params.set('transaction_type', state.typeFilter);
        if (state.sourceFilter.trim()) params.set('source_module', state.sourceFilter.trim());

        const statsQs = state.sourceFilter.trim()
          ? `?source_module=${encodeURIComponent(state.sourceFilter.trim())}`
          : '';

        const [statsRes, journalsRes, txRes] = await Promise.all([
          api.get(`${API_BASE}/stats${statsQs}`, { notifyOnError: false }),
          api.get(`${API_BASE}/journals`, { notifyOnError: false }),
          api.get(`${API_BASE}/transactions?${params.toString()}`, { notifyOnError: false }),
        ]);

        commit('SET_STATS', unwrapData(statsRes, {}));
        commit('SET_JOURNALS', unwrapData(journalsRes, []));
        const txItems = unwrapData(txRes, []);
        commit('SET_TRANSACTIONS', {
          items: txItems,
          total: txRes?.meta?.total ?? txItems.length,
        });
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Erreur lors du chargement de la trésorerie.'));
      } finally {
        commit('SET_LOADING', false);
      }
    },

    async createJournal({ commit, dispatch }: any, { payload, successMessage }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return false;
      commit('SET_SAVING', true);
      commit('SET_ERROR', null);
      try {
        await api.post(`${API_BASE}/journals`, payload, { notifyOnSuccess: successMessage });
        await dispatch('fetchAll');
        return true;
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Création du compte impossible.'));
        return false;
      } finally {
        commit('SET_SAVING', false);
      }
    },

    async deleteJournal({ commit, dispatch }: any, { id, successMessage }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return false;
      commit('SET_ERROR', null);
      try {
        await api.delete(`${API_BASE}/journals/${encodeURIComponent(id)}`, { notifyOnSuccess: successMessage });
        await dispatch('fetchAll');
        return true;
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Suppression impossible.'));
        return false;
      }
    },

    async recordTransaction({ commit, dispatch }: any, { payload, successMessage }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return false;
      commit('SET_SAVING', true);
      commit('SET_ERROR', null);
      try {
        await api.post(`${API_BASE}/transactions`, payload, { notifyOnSuccess: successMessage });
        await dispatch('fetchAll');
        return true;
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Enregistrement impossible.'));
        return false;
      } finally {
        commit('SET_SAVING', false);
      }
    },

    async transfer({ commit, dispatch }: any, { payload, successMessage }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return false;
      commit('SET_SAVING', true);
      commit('SET_ERROR', null);
      try {
        await api.post(`${API_BASE}/transactions/transfer`, payload, { notifyOnSuccess: successMessage });
        await dispatch('fetchAll');
        return true;
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Virement impossible.'));
        return false;
      } finally {
        commit('SET_SAVING', false);
      }
    },

    async reconcile({ commit, dispatch }: any, { id, successMessage }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return false;
      commit('SET_ERROR', null);
      try {
        await api.post(`${API_BASE}/transactions/reconcile`, { transaction_id: id }, { notifyOnSuccess: successMessage });
        await dispatch('fetchAll');
        return true;
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Rapprochement impossible.'));
        return false;
      }
    },

    async deleteTransaction({ commit, dispatch }: any, { id, successMessage }: any) {
      const api = (window as any).melodi?.api;
      if (!api) return false;
      commit('SET_ERROR', null);
      try {
        await api.delete(`${API_BASE}/transactions/${encodeURIComponent(id)}`, { notifyOnSuccess: successMessage });
        await dispatch('fetchAll');
        return true;
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Suppression impossible.'));
        return false;
      }
    },

    async seedDefaults({ commit, dispatch }: any, successMessage: string) {
      const api = (window as any).melodi?.api;
      if (!api) return;
      commit('SET_SEEDING', true);
      commit('SET_ERROR', null);
      try {
        await api.post(`${API_BASE}/seed`, {}, { notifyOnSuccess: successMessage });
        await dispatch('fetchAll');
      } catch (err: any) {
        commit('SET_ERROR', extractError(err, 'Initialisation impossible.'));
      } finally {
        commit('SET_SEEDING', false);
      }
    },
  },
});
