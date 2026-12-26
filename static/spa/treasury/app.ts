// @ts-nocheck
import { createApp } from '/static/base/melodiJS/index.js';
import { router } from './router.js';
import { store } from './store.js';

function readI18n(): Record<string, string> {
  const el = document.getElementById('melodi-treasury-i18n');
  if (!el) return {};
  try {
    return JSON.parse(el.textContent || '{}');
  } catch {
    return {};
  }
}

function iconUrl(name: string, fill = 'currentColor'): string {
  const fn = (window as any)._url;
  if (typeof fn === 'function') {
    return fn('icons', { name, fill });
  }
  return `/static_base_icons?name=${encodeURIComponent(name)}&fill=${encodeURIComponent(fill)}`;
}

function syncTabFromHash() {
  const hash = (window.location.hash || '').replace(/^#/, '');
  const tab = hash.startsWith('/journals') ? 'journals' : 'transactions';
  store.commit('SET_TAB', tab);
}

function bootTreasurySpa() {
  const root = document.getElementById('melodi-treasury-app');
  if (!root) return;

  const i18n = readI18n();
  syncTabFromHash();
  window.addEventListener('hashchange', syncTabFromHash);

  const app = createApp({
    data() {
      return {
        i18n,
        modal: 'none',
        txForm: {
          journal_id: '',
          transaction_type: 'inflow',
          amount: '',
          label: '',
        },
        transferForm: {
          from_journal_id: '',
          to_journal_id: '',
          amount: '',
          label: 'Virement interne',
        },
        journalForm: {
          code: '',
          name: '',
          journal_type: 'cash',
          currency_code: 'XAF',
          opening_balance: '0',
        },
        journalPage: 1,
        journalPerPage: 20,
      };
    },
    computed: {
      state() {
        return store.state;
      },
      sourceModules() {
        const set = new Set<string>();
        for (const tx of store.state.transactions) {
          if (tx.source_module) set.add(tx.source_module);
        }
        return Array.from(set).sort();
      },
      journalMap() {
        const map: Record<string, any> = {};
        for (const j of store.state.journals) {
          map[j.id] = j;
        }
        return map;
      },
      paginatedJournals() {
        const list = store.state.journals || [];
        const helper = (window as any).melodi?.pagination;
        if (helper && typeof helper.slice === 'function') {
          return helper.slice(list, this.journalPage, this.journalPerPage);
        }
        const start = (this.journalPage - 1) * this.journalPerPage;
        return list.slice(start, start + this.journalPerPage);
      },
    },
    methods: {
      iconUrl,
      switchTab(tab: string) {
        store.commit('SET_TAB', tab);
        router.push(`/${tab}`);
      },
      journalName(journalId: string) {
        const j = this.journalMap[journalId];
        return j ? `${j.code} — ${j.name}` : journalId;
      },
      typeLabel(type: string) {
        return this.i18n[`type_${type}`] || type;
      },
      isInflow(type: string) {
        return type === 'inflow' || type === 'transfer_in';
      },
      openModal(kind: string) {
        if (kind === 'tx' && !this.txForm.journal_id && store.state.journals.length > 0) {
          this.txForm.journal_id = store.state.journals[0].id;
        }
        if (kind === 'transfer' && store.state.journals.length >= 2) {
          this.transferForm.from_journal_id = store.state.journals[0].id;
          this.transferForm.to_journal_id = store.state.journals[1].id;
        }
        this.modal = kind;
      },
      closeModal() {
        this.modal = 'none';
      },
      onSearchChange(e: any) {
        store.commit('SET_SEARCH', e?.target?.value ?? '');
        store.dispatch('fetchAll');
      },
      onJournalFilterChange(e: any) {
        store.commit('SET_JOURNAL_FILTER', e?.target?.value ?? '');
        store.dispatch('fetchAll');
      },
      onTypeFilterChange(e: any) {
        store.commit('SET_TYPE_FILTER', e?.target?.value ?? '');
        store.dispatch('fetchAll');
      },
      onSourceFilterChange(e: any) {
        store.commit('SET_SOURCE_FILTER', e?.target?.value ?? '');
        store.dispatch('fetchAll');
      },
      onTxPageChange(e: CustomEvent) {
        store.commit('SET_TX_PAGE', Number(e?.detail?.page) || 1);
        store.dispatch('fetchAll');
      },
      onTxPerPageChange(e: CustomEvent) {
        store.commit('SET_TX_PER_PAGE', Number(e?.detail?.perPage) || 20);
        store.dispatch('fetchAll');
      },
      onJournalsPageChange(e: CustomEvent) {
        this.journalPage = Number(e?.detail?.page) || 1;
      },
      onJournalsPerPageChange(e: CustomEvent) {
        this.journalPerPage = Number(e?.detail?.perPage) || 20;
        this.journalPage = 1;
      },
      async submitTransaction() {
        const ok = await store.dispatch('recordTransaction', {
          payload: { ...this.txForm },
          successMessage: this.i18n.saved_ok || 'Enregistré.',
        });
        if (ok) {
          this.modal = 'none';
          this.txForm = {
            journal_id: store.state.journals[0]?.id || '',
            transaction_type: 'inflow',
            amount: '',
            label: '',
          };
        }
      },
      async submitTransfer() {
        const ok = await store.dispatch('transfer', {
          payload: { ...this.transferForm },
          successMessage: this.i18n.saved_ok || 'Virement effectué.',
        });
        if (ok) {
          this.modal = 'none';
          this.transferForm.amount = '';
        }
      },
      async submitJournal() {
        const ok = await store.dispatch('createJournal', {
          payload: { ...this.journalForm },
          successMessage: this.i18n.saved_ok || 'Compte créé.',
        });
        if (ok) {
          this.modal = 'none';
          this.journalForm = {
            code: '',
            name: '',
            journal_type: 'cash',
            currency_code: 'XAF',
            opening_balance: '0',
          };
        }
      },
      async doReconcile(id: string) {
        await store.dispatch('reconcile', {
          id,
          successMessage: this.i18n.reconciled_ok || 'Rapproché.',
        });
      },
      async doDeleteTx(id: string) {
        if (!window.confirm(this.i18n.confirm_delete_tx || 'Supprimer ce mouvement ?')) return;
        await store.dispatch('deleteTransaction', {
          id,
          successMessage: this.i18n.deleted_ok || 'Supprimé.',
        });
      },
      async doDeleteJournal(id: string) {
        if (!window.confirm(this.i18n.confirm_delete_journal || 'Supprimer ce compte ?')) return;
        await store.dispatch('deleteJournal', {
          id,
          successMessage: this.i18n.deleted_ok || 'Supprimé.',
        });
      },
      async doSeed() {
        await store.dispatch('seedDefaults', this.i18n.seeded_ok || 'Comptes initialisés.');
      },
    },
    template: `
      <div class="tr-container">
        <div class="tr-header">
          <div>
            <h1 class="tr-header-title">[[ i18n.title ]]</h1>
            <p class="tr-header-subtitle">[[ i18n.subtitle ]]</p>
          </div>
          <div class="tr-header-actions">
            <button type="button" class="ds-btn ds-btn-secondary" @click="doSeed" :disabled="state.seeding">
              [[ i18n.btn_seed ]]
            </button>
            <button type="button" class="ds-btn ds-btn-secondary" @click="openModal('transfer')" :disabled="state.journals.length < 2">
              [[ i18n.btn_transfer ]]
            </button>
            <button type="button" class="ds-btn ds-btn-secondary" @click="openModal('journal')">
              [[ i18n.btn_new_journal ]]
            </button>
            <button type="button" class="ds-btn ds-btn-primary" @click="openModal('tx')" :disabled="state.journals.length === 0">
              [[ i18n.btn_record ]]
            </button>
          </div>
        </div>

        <div class="row g-3 mt-1">
          <div class="col-6 col-md-3">
            <div class="ds-card tr-kpi-card">
              <span class="tr-kpi-label">[[ i18n.kpi_balance ]]</span>
              <span class="tr-kpi-value">[[ state.stats.total_balance ]]</span>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="ds-card tr-kpi-card">
              <span class="tr-kpi-label">[[ i18n.kpi_inflows ]]</span>
              <span class="tr-kpi-value tr-kpi-value--positive">[[ state.stats.total_inflows ]]</span>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="ds-card tr-kpi-card">
              <span class="tr-kpi-label">[[ i18n.kpi_outflows ]]</span>
              <span class="tr-kpi-value tr-kpi-value--negative">[[ state.stats.total_outflows ]]</span>
            </div>
          </div>
          <div class="col-6 col-md-3">
            <div class="ds-card tr-kpi-card">
              <span class="tr-kpi-label">[[ i18n.kpi_unreconciled ]]</span>
              <span class="tr-kpi-value">[[ state.stats.unreconciled_count ]]</span>
            </div>
          </div>
        </div>

        <div class="tr-tabs mt-3">
          <button
            type="button"
            class="ds-btn tr-tab-btn"
            :class="state.activeTab === 'transactions' ? 'ds-btn-primary' : 'ds-btn-ghost'"
            @click="switchTab('transactions')">
            <img :src="iconUrl('swap_horiz', state.activeTab === 'transactions' ? 'white' : 'currentColor')" alt="" width="16" height="16" />
            <span>[[ i18n.tab_transactions ]] ([[ state.totalTransactions ]])</span>
          </button>
          <button
            type="button"
            class="ds-btn tr-tab-btn"
            :class="state.activeTab === 'journals' ? 'ds-btn-primary' : 'ds-btn-ghost'"
            @click="switchTab('journals')">
            <img :src="iconUrl('account_balance_wallet', state.activeTab === 'journals' ? 'white' : 'currentColor')" alt="" width="16" height="16" />
            <span>[[ i18n.tab_journals ]] ([[ state.journals.length ]])</span>
          </button>
        </div>

        <div v-if="state.error" class="ds-alert ds-alert-danger mt-3">[[ state.error ]]</div>

        <!-- Onglet Mouvements -->
        <div v-if="state.activeTab === 'transactions'" class="ds-card p-3 mt-3">
          <div class="tr-toolbar mb-3">
            <input
              type="search"
              class="ds-input"
              :value="state.search"
              :placeholder="i18n.search_placeholder"
              @change="onSearchChange" />
            <select class="ds-input" :value="state.journalFilter" @change="onJournalFilterChange">
              <option value="">[[ i18n.filter_all_journals ]]</option>
              <option v-for="j in state.journals" :key="j.id" :value="j.id">[[ j.code ]] — [[ j.name ]]</option>
            </select>
            <select class="ds-input" :value="state.typeFilter" @change="onTypeFilterChange">
              <option value="">[[ i18n.filter_all_types ]]</option>
              <option value="inflow">[[ i18n.type_inflow ]]</option>
              <option value="outflow">[[ i18n.type_outflow ]]</option>
            </select>
            <select class="ds-input" :value="state.sourceFilter" @change="onSourceFilterChange">
              <option value="">[[ i18n.filter_all_sources ]]</option>
              <option v-for="src in sourceModules" :key="src" :value="src">[[ src ]]</option>
            </select>
          </div>

          <div class="tr-table-wrap">
            <table class="ds-table w-100">
              <thead>
                <tr>
                  <th>[[ i18n.col_reference ]]</th>
                  <th>[[ i18n.col_journal ]]</th>
                  <th>[[ i18n.col_label ]]</th>
                  <th>[[ i18n.col_type ]]</th>
                  <th>[[ i18n.col_amount ]]</th>
                  <th>[[ i18n.col_status ]]</th>
                  <th>[[ i18n.col_origin ]]</th>
                  <th>[[ i18n.col_actions ]]</th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="!state.loading && state.transactions.length === 0">
                  <td colspan="8" class="text-center py-4">[[ i18n.empty_transactions ]]</td>
                </tr>
                <tr v-for="tx in state.transactions" :key="tx.id">
                  <td><code>[[ tx.reference ]]</code></td>
                  <td>[[ journalName(tx.journal_id) ]]</td>
                  <td>[[ tx.label ]]</td>
                  <td>[[ typeLabel(tx.transaction_type) ]]</td>
                  <td>
                    <span :class="isInflow(tx.transaction_type) ? 'tr-amount-in' : 'tr-amount-out'">
                      [[ isInflow(tx.transaction_type) ? '+' : '-' ]][[ tx.amount ]] [[ tx.currency_code ]]
                    </span>
                  </td>
                  <td>
                    <span class="ds-badge" :class="tx.is_reconciled ? 'ds-badge-success' : 'ds-badge-warning'">
                      [[ tx.is_reconciled ? i18n.status_reconciled : i18n.status_pending ]]
                    </span>
                  </td>
                  <td>
                    <a
                      v-if="tx.source_url"
                      :href="tx.source_url"
                      class="tr-origin-badge"
                      :class="tx.source_module !== 'melodi_treasury' ? 'tr-origin-badge--external' : ''">
                      [[ tx.source_module ]]
                    </a>
                    <span
                      v-else
                      class="tr-origin-badge"
                      :class="tx.source_module !== 'melodi_treasury' ? 'tr-origin-badge--external' : ''">
                      [[ tx.source_module ]]
                    </span>
                  </td>
                  <td class="d-flex gap-2">
                    <button
                      v-if="!tx.is_reconciled"
                      type="button"
                      class="ds-btn ds-btn-sm ds-btn-secondary"
                      @click="doReconcile(tx.id)">
                      [[ i18n.btn_reconcile ]]
                    </button>
                    <button
                      type="button"
                      class="ds-btn ds-btn-sm ds-btn-danger"
                      @click="doDeleteTx(tx.id)">
                      [[ i18n.btn_delete ]]
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <ds-pagination
            :page="state.txPage"
            :per-page="state.txPerPage"
            :total="state.totalTransactions"
            @page-change="onTxPageChange"
            @per-page-change="onTxPerPageChange"
          ></ds-pagination>
        </div>

        <!-- Onglet Caisses & Banques -->
        <div v-if="state.activeTab === 'journals'" class="ds-card p-3 mt-3">
          <div class="tr-table-wrap">
            <table class="ds-table w-100">
              <thead>
                <tr>
                  <th>[[ i18n.col_code ]]</th>
                  <th>[[ i18n.col_name ]]</th>
                  <th>[[ i18n.col_journal_type ]]</th>
                  <th>[[ i18n.col_balance ]]</th>
                  <th>[[ i18n.col_origin ]]</th>
                  <th>[[ i18n.col_actions ]]</th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="!state.loading && state.journals.length === 0">
                  <td colspan="6" class="text-center py-4">[[ i18n.empty_journals ]]</td>
                </tr>
                <tr v-for="j in paginatedJournals" :key="j.id">
                  <td><code>[[ j.code ]]</code></td>
                  <td>[[ j.name ]]</td>
                  <td>[[ j.journal_type ]]</td>
                  <td><strong>[[ j.current_balance ]] [[ j.currency_code ]]</strong></td>
                  <td>
                    <span
                      class="tr-origin-badge"
                      :class="j.source_module !== 'melodi_treasury' ? 'tr-origin-badge--external' : ''">
                      [[ j.source_module ]]
                    </span>
                  </td>
                  <td>
                    <button
                      type="button"
                      class="ds-btn ds-btn-sm ds-btn-danger"
                      @click="doDeleteJournal(j.id)">
                      [[ i18n.btn_delete ]]
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <ds-pagination
            :page="journalPage"
            :per-page="journalPerPage"
            :total="state.journals.length"
            @page-change="onJournalsPageChange"
            @per-page-change="onJournalsPerPageChange"
          ></ds-pagination>
        </div>

        <!-- Modale Nouveau Mouvement -->
        <div v-if="modal === 'tx'" class="tr-modal-backdrop" @click.self="closeModal">
          <form class="ds-card tr-modal-dialog" @submit.prevent="submitTransaction">
            <h3 class="mb-3">[[ i18n.modal_tx_title ]]</h3>
            <div class="row g-3">
              <div class="col-12">
                <label class="ds-label">[[ i18n.field_journal ]]</label>
                <select class="ds-input w-100" v-model="txForm.journal_id" required>
                  <option v-for="j in state.journals" :key="j.id" :value="j.id">[[ j.code ]] — [[ j.name ]]</option>
                </select>
              </div>
              <div class="col-12 col-md-6">
                <label class="ds-label">[[ i18n.field_type ]]</label>
                <select class="ds-input w-100" v-model="txForm.transaction_type" required>
                  <option value="inflow">[[ i18n.type_inflow ]]</option>
                  <option value="outflow">[[ i18n.type_outflow ]]</option>
                </select>
              </div>
              <div class="col-12 col-md-6">
                <label class="ds-label">[[ i18n.field_amount ]]</label>
                <input type="number" step="0.01" min="0.01" class="ds-input w-100" v-model="txForm.amount" required />
              </div>
              <div class="col-12">
                <label class="ds-label">[[ i18n.field_label ]]</label>
                <input type="text" class="ds-input w-100" v-model="txForm.label" required />
              </div>
            </div>
            <div class="tr-modal-footer">
              <button type="button" class="ds-btn ds-btn-secondary" @click="closeModal">[[ i18n.btn_cancel ]]</button>
              <button type="submit" class="ds-btn ds-btn-primary" :disabled="state.saving">[[ i18n.btn_save ]]</button>
            </div>
          </form>
        </div>

        <!-- Modale Virement Interne -->
        <div v-if="modal === 'transfer'" class="tr-modal-backdrop" @click.self="closeModal">
          <form class="ds-card tr-modal-dialog" @submit.prevent="submitTransfer">
            <h3 class="mb-3">[[ i18n.modal_transfer_title ]]</h3>
            <div class="row g-3">
              <div class="col-12 col-md-6">
                <label class="ds-label">[[ i18n.field_from_journal ]]</label>
                <select class="ds-input w-100" v-model="transferForm.from_journal_id" required>
                  <option v-for="j in state.journals" :key="j.id" :value="j.id">[[ j.code ]] — [[ j.name ]]</option>
                </select>
              </div>
              <div class="col-12 col-md-6">
                <label class="ds-label">[[ i18n.field_to_journal ]]</label>
                <select class="ds-input w-100" v-model="transferForm.to_journal_id" required>
                  <option v-for="j in state.journals" :key="j.id" :value="j.id">[[ j.code ]] — [[ j.name ]]</option>
                </select>
              </div>
              <div class="col-12 col-md-6">
                <label class="ds-label">[[ i18n.field_amount ]]</label>
                <input type="number" step="0.01" min="0.01" class="ds-input w-100" v-model="transferForm.amount" required />
              </div>
              <div class="col-12 col-md-6">
                <label class="ds-label">[[ i18n.field_label ]]</label>
                <input type="text" class="ds-input w-100" v-model="transferForm.label" required />
              </div>
            </div>
            <div class="tr-modal-footer">
              <button type="button" class="ds-btn ds-btn-secondary" @click="closeModal">[[ i18n.btn_cancel ]]</button>
              <button type="submit" class="ds-btn ds-btn-primary" :disabled="state.saving">[[ i18n.btn_save ]]</button>
            </div>
          </form>
        </div>

        <!-- Modale Nouveau Compte -->
        <div v-if="modal === 'journal'" class="tr-modal-backdrop" @click.self="closeModal">
          <form class="ds-card tr-modal-dialog" @submit.prevent="submitJournal">
            <h3 class="mb-3">[[ i18n.modal_journal_title ]]</h3>
            <div class="row g-3">
              <div class="col-12 col-md-4">
                <label class="ds-label">[[ i18n.field_code ]]</label>
                <input type="text" class="ds-input w-100" v-model="journalForm.code" required />
              </div>
              <div class="col-12 col-md-8">
                <label class="ds-label">[[ i18n.field_name ]]</label>
                <input type="text" class="ds-input w-100" v-model="journalForm.name" required />
              </div>
              <div class="col-12 col-md-4">
                <label class="ds-label">[[ i18n.field_journal_type ]]</label>
                <select class="ds-input w-100" v-model="journalForm.journal_type">
                  <option value="cash">cash</option>
                  <option value="bank">bank</option>
                  <option value="mobile_money">mobile_money</option>
                  <option value="other">other</option>
                </select>
              </div>
              <div class="col-12 col-md-4">
                <label class="ds-label">[[ i18n.field_currency ]]</label>
                <input type="text" class="ds-input w-100" v-model="journalForm.currency_code" />
              </div>
              <div class="col-12 col-md-4">
                <label class="ds-label">[[ i18n.field_opening_balance ]]</label>
                <input type="number" step="0.01" class="ds-input w-100" v-model="journalForm.opening_balance" />
              </div>
            </div>
            <div class="tr-modal-footer">
              <button type="button" class="ds-btn ds-btn-secondary" @click="closeModal">[[ i18n.btn_cancel ]]</button>
              <button type="submit" class="ds-btn ds-btn-primary" :disabled="state.saving">[[ i18n.btn_save ]]</button>
            </div>
          </form>
        </div>
      </div>
    `,
  });

  app.use(router);
  app.use(store);
  app.mount(root);
  void store.dispatch('fetchAll');
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bootTreasurySpa);
} else {
  bootTreasurySpa();
}
