<template>
  <AppPage width="wide">
    <AppPageHeader :eyebrow="t('ui.page.collection_eyebrow')" :title="t('bank.title')">
      <template #actions>
        <Button
          :label="t('bank.import_statement')"
          icon="pi pi-upload"
          severity="secondary"
          @click="importDialogVisible = true"
        />
        <Button
          :label="t('bank.new_deposit')"
          icon="pi pi-inbox"
          severity="secondary"
          @click="openDepositDialog"
        />
        <Button
          :label="t('bank.new_transaction')"
          icon="pi pi-plus"
          @click="txDialogVisible = true"
        />
      </template>
    </AppPageHeader>

    <section class="app-stat-grid">
      <template v-if="pendingDeposits.length > 0">
        <AppStatCard
          :label="t('bank.deposits_title')"
          :value="displayedDeposits.length"
          :caption="t('bank.metrics.pending_payments', { count: pendingDeposits.length })"
          tone="warn"
        />
        <AppStatCard
          :label="t('bank.current_balance')"
          :value="displayBalanceValue"
          :caption="currentBalanceCaption"
        />
        <AppStatCard
          :label="t('bank.funds_chart_savings_account')"
          :value="formatAmount(balanceEpargne)"
        />
        <AppStatCard
          :label="t('bank.period_variation')"
          :value="formatSignedAmount(displayedPeriodVariation)"
          :caption="periodVariationCaption"
          :tone="displayedPeriodVariationTone"
        />
        <AppStatCard
          :label="t('bank.transactions_title')"
          :value="displayedTransactions.length"
          :caption="t('bank.metrics.transactions_total', { count: transactions.length })"
        />
      </template>
      <template v-else>
        <AppStatCard
          :label="t('bank.current_balance')"
          :value="displayBalanceValue"
          :caption="currentBalanceCaption"
        />
        <AppStatCard
          :label="t('bank.funds_chart_savings_account')"
          :value="formatAmount(balanceEpargne)"
        />
        <AppStatCard
          :label="t('bank.period_variation')"
          :value="formatSignedAmount(displayedPeriodVariation)"
          :caption="periodVariationCaption"
          :tone="displayedPeriodVariationTone"
        />
        <AppStatCard
          :label="t('bank.transactions_title')"
          :value="displayedTransactions.length"
          :caption="t('bank.metrics.transactions_total', { count: transactions.length })"
        />
        <AppStatCard
          :label="t('bank.deposits_title')"
          :value="displayedDeposits.length"
          :caption="t('bank.metrics.pending_payments', { count: pendingDeposits.length })"
          tone="warn"
        />
      </template>
    </section>

    <AppPanel :title="t('bank.funds_chart_title')" dense>
      <p class="bank-chart-panel__intro">{{ t('bank.funds_chart_intro') }}</p>
      <TrendLineChart
        :data="fundsChartData"
        :series="fundsChartSeries"
        :empty-label="t('bank.funds_chart_empty')"
        :ariaLabel="t('bank.funds_chart_title')"
      />
    </AppPanel>

    <BankPendingDepositsPanel :deposits="pendingDeposits" @refresh="loadAll" />

    <AppPanel :title="t('bank.title')" dense>
      <div class="app-toolbar">
        <div class="app-filter-grid">
          <div class="app-field app-field--span-2">
            <label class="app-field__label">{{ t('common.filter_placeholder') }}</label>
            <InputText v-model="activeGlobalFilter" :placeholder="t('common.filter_placeholder')" />
          </div>
          <div class="app-field">
            <label class="app-field__label">{{ t('common.reset_filters') }}</label>
            <Button
              icon="pi pi-filter-slash"
              severity="secondary"
              outlined
              :disabled="!activeHasFilters"
              @click="resetActiveFilters"
            />
          </div>
          <div class="app-field">
            <label class="app-field__label">&nbsp;</label>
            <Button
              :label="t('common.export_excel')"
              icon="pi pi-file-excel"
              severity="secondary"
              outlined
              size="small"
              @click="doExportExcel"
            />
          </div>
          <div class="app-field">
            <label class="app-field__label">&nbsp;</label>
            <Button
              data-testid="bank-show-all-history"
              :label="t('bank.show_all_history')"
              :icon="showAllHistory ? 'pi pi-calendar-times' : 'pi pi-calendar'"
              :severity="showAllHistory ? 'primary' : 'secondary'"
              outlined
              size="small"
              @click="showAllHistory = !showAllHistory; loadAll()"
            />
          </div>
        </div>
      </div>

      <Tabs v-model:value="activeTab">
        <TabList>
          <Tab value="transactions_courant">{{ t('bank.tab_courant') }}</Tab>
          <Tab value="transactions_epargne">{{ t('bank.tab_epargne') }}</Tab>
          <Tab value="deposits">{{ t('bank.deposits_title') }}</Tab>
        </TabList>

        <TabPanels>
          <TabPanel value="transactions_courant">
            <div class="bank-panel-toolbar">
              <ToggleButton
                v-model="unreconciledOnly"
                :on-label="t('bank.tx_reconciled')"
                :off-label="t('bank.tx_reconciled')"
                @change="loadTransactions"
              />
              <Button
                :label="t('bank.reconcile_all_visible')"
                icon="pi pi-check-square"
                severity="secondary"
                size="small"
                :loading="reconcilingAll"
                :disabled="unreconciledVisibleCount === 0"
                @click="reconcileAllVisible"
              />
              <Button
                :label="t('bank.reconcile_before_date')"
                icon="pi pi-calendar-minus"
                severity="secondary"
                size="small"
                @click="openReconcileBeforePopover"
              />
            </div>
            <AppListLimitBanner
              :view-key="LIMIT_VIEW_TX"
              :fetched-count="transactions.length"
              :limit="limitStore.systemLimit"
              @reload="loadTransactions"
            />
            <template v-if="isMobile">
              <AppMobileCardList :items="transactionRows" :empty-message="t('bank.transactions_empty')">
                <template #card="{ item: data }">
                  <div class="app-mobile-card-row app-mobile-card-row--between">
                    <span class="app-mobile-card-label">{{ formatDisplayDate(data.date) }}</span>
                    <span
                      class="app-mobile-card-value"
                      style="font-weight:700"
                      :class="parseFloat(data.amount) >= 0 ? 'bank-positive' : 'bank-negative'"
                    >{{ formatAmount(data.amount) }} €</span>
                  </div>
                  <div class="app-mobile-card-row">
                    <span class="app-mobile-card-value">{{ data.description }}</span>
                  </div>
                  <div class="app-mobile-card-row app-mobile-card-row--between">
                    <Tag
                      :value="t(`bank.categories.${data.detected_category}`)"
                      class="bank-detected-category-tag"
                    />
                    <Tag
                      v-if="data.reconciled"
                      :value="t('bank.tx_reconciled_yes')"
                      severity="success"
                    />
                    <Button
                      v-else-if="!data.provisional_deposit"
                      :label="t('bank.tx_reconciled_no')"
                      icon="pi pi-check"
                      size="small"
                      severity="secondary"
                      outlined
                      @click="reconcile(data)"
                    />
                    <Tag
                      v-else
                      :value="t('bank.tx_awaiting_statement')"
                      :title="t('bank.tx_awaiting_statement_hint')"
                      severity="warn"
                    />
                  </div>
                  <div class="app-mobile-card-actions">
                    <AppRowActions
                      v-if="txPrimaryAction(data) || txMenuItems(data).length"
                      :primary="txPrimaryAction(data) ?? undefined"
                      :menu-items="txMenuItems(data)"
                      :menu-aria-label="t('common.actions')"
                    />
                    <Button
                      :icon="categoryEditIcon(data)"
                      size="small"
                      text
                      severity="secondary"
                      :title="categoryEditTitle(data)"
                      @click="openCategoryEdit($event, data)"
                    />
                  </div>
                </template>
              </AppMobileCardList>
            </template>
            <DataTable
              v-else
              v-model:filters="transactionTableFilters"
              :value="transactionRows"
              :loading="loadingTx"
              class="app-data-table"
              filter-display="menu"
              striped-rows
              paginator
              :rows="50"
              :rows-per-page-options="[20, 50, 100, 500]"
              :global-filter-fields="[
                'date',
                'amount',
                'description',
                'reconciled_with',
                'balance_after',
                'reconciled_label',
                'detected_category_label',
                'source_label',
              ]"
              data-key="id"
              size="small"
              row-hover
              sort-field="date"
              :sort-order="-1"
              removable-sort
              @value-change="syncDisplayedTransactions"
            >
              <Column
                field="date"
                :header="t('bank.tx_date')"
                sortable
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">{{ formatDisplayDate(data.date) }}</template>
                <template #filter="{ filterModel }">
                  <AppDateRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="amount_value"
                :header="t('bank.tx_amount')"
                class="app-money bank-table__amount"
                sortable
                filter-field="amount_value"
                data-type="numeric"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <span :class="parseFloat(data.amount) >= 0 ? 'bank-positive' : 'bank-negative'">
                    {{ formatAmount(data.amount) }}
                  </span>
                </template>
                <template #filter="{ filterModel }">
                  <AppNumberRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="description"
                :header="t('bank.tx_description')"
                class="bank-table__description"
                sortable
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #filter="{ filterModel }">
                  <InputText v-model="filterModel.value" :placeholder="t('bank.tx_description')" />
                </template>
              </Column>
              <Column
                field="reconciled_with"
                :header="t('bank.tx_reference')"
                class="bank-table__reference"
                sortable
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #filter="{ filterModel }">
                  <InputText v-model="filterModel.value" :placeholder="t('bank.tx_reference')" />
                </template>
              </Column>
              <Column
                field="balance_after_value"
                :header="t('bank.tx_balance_short')"
                class="bank-table__balance"
                sortable
                filter-field="balance_after_value"
                data-type="numeric"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">{{ formatAmount(data.balance_after) }}</template>
                <template #filter="{ filterModel }">
                  <AppNumberRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="reconciled_label"
                :header="t('bank.tx_reconciled_short')"
                class="bank-table__reconciled"
                sortable
                filter-field="reconciled"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <Tag
                    v-if="data.reconciled"
                    :value="t('bank.tx_reconciled_yes')"
                    severity="success"
                    class="bank-reconciled-tag"
                  />
                  <Button
                    v-else-if="!data.provisional_deposit"
                    :label="t('bank.tx_reconciled_no')"
                    icon="pi pi-check"
                    size="small"
                    severity="secondary"
                    outlined
                    class="bank-reconcile-btn"
                    @click="reconcile(data)"
                  />
                  <Tag
                    v-else
                    :value="t('bank.tx_awaiting_statement')"
                    :title="t('bank.tx_awaiting_statement_hint')"
                    severity="warn"
                  />
                </template>
                <template #filter="{ filterModel, filterCallback }">
                  <AppFilterMultiSelect
                    v-model="filterModel.value"
                    :options="yesNoOptions"
                    option-label="label"
                    option-value="value"
                    :placeholder="t('common.all')"
                    display="chip"
                    show-clear
                    :filter-callback="filterCallback"
                  />
                </template>
              </Column>
              <Column
                field="detected_category_label"
                :header="t('bank.tx_category_short')"
                class="bank-table__category"
                sortable
                filter-field="detected_category"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <div class="bank-category-cell">
                    <Tag
                      class="bank-detected-category-tag"
                      :value="t(`bank.categories.${data.detected_category}`)"
                    />
                    <Button
                      :icon="categoryEditIcon(data)"
                      size="small"
                      text
                      severity="secondary"
                      class="bank-category-edit-btn"
                      :title="categoryEditTitle(data)"
                      @click="openCategoryEdit($event, data)"
                    />
                  </div>
                </template>
                <template #filter="{ filterModel, filterCallback }">
                  <AppFilterMultiSelect
                    v-model="filterModel.value"
                    :options="categoryOptions"
                    option-label="label"
                    option-value="value"
                    :placeholder="t('common.all')"
                    display="chip"
                    show-clear
                    :filter-callback="filterCallback"
                  />
                </template>
              </Column>
              <Column
                field="source_label"
                :header="t('bank.tx_source_short')"
                class="bank-table__source"
                sortable
                filter-field="source"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <Tag
                    :value="t(`bank.sources.${data.source}`)"
                    :severity="data.source === 'system_opening' ? 'info' : 'secondary'"
                  />
                </template>
                <template #filter="{ filterModel, filterCallback }">
                  <AppFilterMultiSelect
                    v-model="filterModel.value"
                    :options="sourceOptions"
                    option-label="label"
                    option-value="value"
                    :placeholder="t('common.all')"
                    display="chip"
                    show-clear
                    :filter-callback="filterCallback"
                  />
                </template>
              </Column>
              <Column :header="t('common.actions')" style="width: 7.25rem">
                <template #body="{ data }">
                  <AppRowActions
                    v-if="txPrimaryAction(data) || txMenuItems(data).length"
                    :primary="txPrimaryAction(data) ?? undefined"
                    :menu-items="txMenuItems(data)"
                    :menu-aria-label="t('common.actions')"
                  />
                </template>
              </Column>
              <template #empty>
                <div class="app-empty-state">{{ t('bank.transactions_empty') }}</div>
              </template>
            </DataTable>
          </TabPanel>

          <TabPanel value="transactions_epargne">
            <div class="bank-panel-toolbar">
              <ToggleButton
                v-model="unreconciledOnly"
                :on-label="t('bank.tx_reconciled')"
                :off-label="t('bank.tx_reconciled')"
                @change="loadTransactions"
              />
              <Button
                :label="t('bank.reconcile_all_visible')"
                icon="pi pi-check-square"
                severity="secondary"
                size="small"
                :loading="reconcilingAll"
                :disabled="unreconciledVisibleCount === 0"
                @click="reconcileAllVisible"
              />
              <Button
                :label="t('bank.reconcile_before_date')"
                icon="pi pi-calendar-minus"
                severity="secondary"
                size="small"
                @click="openReconcileBeforePopover"
              />
            </div>
            <AppListLimitBanner
              :view-key="LIMIT_VIEW_TX"
              :fetched-count="transactions.length"
              :limit="limitStore.systemLimit"
              @reload="loadTransactions"
            />
            <template v-if="isMobile">
              <AppMobileCardList :items="transactionRows" :empty-message="t('bank.transactions_empty')">
                <template #card="{ item: data }">
                  <div class="app-mobile-card-row app-mobile-card-row--between">
                    <span class="app-mobile-card-label">{{ formatDisplayDate(data.date) }}</span>
                    <span
                      class="app-mobile-card-value"
                      style="font-weight:700"
                      :class="parseFloat(data.amount) >= 0 ? 'bank-positive' : 'bank-negative'"
                    >{{ formatAmount(data.amount) }} €</span>
                  </div>
                  <div class="app-mobile-card-row">
                    <span class="app-mobile-card-value">{{ data.description }}</span>
                  </div>
                  <div class="app-mobile-card-row app-mobile-card-row--between">
                    <Tag
                      :value="t(`bank.categories.${data.detected_category}`)"
                      class="bank-detected-category-tag"
                    />
                    <Tag
                      v-if="data.reconciled"
                      :value="t('bank.tx_reconciled_yes')"
                      severity="success"
                    />
                    <Button
                      v-else-if="!data.provisional_deposit"
                      :label="t('bank.tx_reconciled_no')"
                      icon="pi pi-check"
                      size="small"
                      severity="secondary"
                      outlined
                      @click="reconcile(data)"
                    />
                    <Tag
                      v-else
                      :value="t('bank.tx_awaiting_statement')"
                      :title="t('bank.tx_awaiting_statement_hint')"
                      severity="warn"
                    />
                  </div>
                  <div class="app-mobile-card-actions">
                    <AppRowActions
                      v-if="txPrimaryAction(data) || txMenuItems(data).length"
                      :primary="txPrimaryAction(data) ?? undefined"
                      :menu-items="txMenuItems(data)"
                      :menu-aria-label="t('common.actions')"
                    />
                    <Button
                      :icon="categoryEditIcon(data)"
                      size="small"
                      text
                      severity="secondary"
                      :title="categoryEditTitle(data)"
                      @click="openCategoryEdit($event, data)"
                    />
                  </div>
                </template>
              </AppMobileCardList>
            </template>
            <DataTable
              v-else
              v-model:filters="transactionTableFilters"
              :value="transactionRows"
              :loading="loadingTx"
              class="app-data-table"
              filter-display="menu"
              striped-rows
              paginator
              :rows="50"
              :rows-per-page-options="[20, 50, 100, 500]"
              :global-filter-fields="[
                'date',
                'amount',
                'description',
                'reconciled_with',
                'balance_after',
                'reconciled_label',
                'detected_category_label',
                'source_label',
              ]"
              data-key="id"
              size="small"
              row-hover
              sort-field="date"
              :sort-order="-1"
              removable-sort
              @value-change="syncDisplayedTransactions"
            >
              <Column
                field="date"
                :header="t('bank.tx_date')"
                sortable
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">{{ formatDisplayDate(data.date) }}</template>
                <template #filter="{ filterModel }">
                  <AppDateRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="amount_value"
                :header="t('bank.tx_amount')"
                class="app-money bank-table__amount"
                sortable
                filter-field="amount_value"
                data-type="numeric"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <span :class="parseFloat(data.amount) >= 0 ? 'bank-positive' : 'bank-negative'">
                    {{ formatAmount(data.amount) }}
                  </span>
                </template>
                <template #filter="{ filterModel }">
                  <AppNumberRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="description"
                :header="t('bank.tx_description')"
                class="bank-table__description"
                sortable
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #filter="{ filterModel }">
                  <InputText v-model="filterModel.value" :placeholder="t('bank.tx_description')" />
                </template>
              </Column>
              <Column
                field="reconciled_with"
                :header="t('bank.tx_reference')"
                class="bank-table__reference"
                sortable
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #filter="{ filterModel }">
                  <InputText v-model="filterModel.value" :placeholder="t('bank.tx_reference')" />
                </template>
              </Column>
              <Column
                field="balance_after_value"
                :header="t('bank.tx_balance_short')"
                class="bank-table__balance"
                sortable
                filter-field="balance_after_value"
                data-type="numeric"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">{{ formatAmount(data.balance_after) }}</template>
                <template #filter="{ filterModel }">
                  <AppNumberRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="reconciled_label"
                :header="t('bank.tx_reconciled_short')"
                class="bank-table__reconciled"
                sortable
                filter-field="reconciled"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <Tag
                    v-if="data.reconciled"
                    :value="t('bank.tx_reconciled_yes')"
                    severity="success"
                    class="bank-reconciled-tag"
                  />
                  <Button
                    v-else-if="!data.provisional_deposit"
                    :label="t('bank.tx_reconciled_no')"
                    icon="pi pi-check"
                    size="small"
                    severity="secondary"
                    outlined
                    class="bank-reconcile-btn"
                    @click="reconcile(data)"
                  />
                  <Tag
                    v-else
                    :value="t('bank.tx_awaiting_statement')"
                    :title="t('bank.tx_awaiting_statement_hint')"
                    severity="warn"
                  />
                </template>
                <template #filter="{ filterModel, filterCallback }">
                  <AppFilterMultiSelect
                    v-model="filterModel.value"
                    :options="yesNoOptions"
                    option-label="label"
                    option-value="value"
                    :placeholder="t('common.all')"
                    display="chip"
                    show-clear
                    :filter-callback="filterCallback"
                  />
                </template>
              </Column>
              <Column
                field="detected_category_label"
                :header="t('bank.tx_category_short')"
                class="bank-table__category"
                sortable
                filter-field="detected_category"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <div class="bank-category-cell">
                    <Tag
                      class="bank-detected-category-tag"
                      :value="t(`bank.categories.${data.detected_category}`)"
                    />
                    <Button
                      :icon="categoryEditIcon(data)"
                      size="small"
                      text
                      severity="secondary"
                      class="bank-category-edit-btn"
                      :title="categoryEditTitle(data)"
                      @click="openCategoryEdit($event, data)"
                    />
                  </div>
                </template>
                <template #filter="{ filterModel, filterCallback }">
                  <AppFilterMultiSelect
                    v-model="filterModel.value"
                    :options="categoryOptions"
                    option-label="label"
                    option-value="value"
                    :placeholder="t('common.all')"
                    display="chip"
                    show-clear
                    :filter-callback="filterCallback"
                  />
                </template>
              </Column>
              <Column
                field="source_label"
                :header="t('bank.tx_source_short')"
                class="bank-table__source"
                sortable
                filter-field="source"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <Tag
                    :value="t(`bank.sources.${data.source}`)"
                    :severity="data.source === 'system_opening' ? 'info' : 'secondary'"
                  />
                </template>
                <template #filter="{ filterModel, filterCallback }">
                  <AppFilterMultiSelect
                    v-model="filterModel.value"
                    :options="sourceOptions"
                    option-label="label"
                    option-value="value"
                    :placeholder="t('common.all')"
                    display="chip"
                    show-clear
                    :filter-callback="filterCallback"
                  />
                </template>
              </Column>
              <Column :header="t('common.actions')" style="width: 7.25rem">
                <template #body="{ data }">
                  <AppRowActions
                    v-if="txPrimaryAction(data) || txMenuItems(data).length"
                    :primary="txPrimaryAction(data) ?? undefined"
                    :menu-items="txMenuItems(data)"
                    :menu-aria-label="t('common.actions')"
                  />
                </template>
              </Column>
              <template #empty>
                <div class="app-empty-state">{{ t('bank.transactions_empty') }}</div>
              </template>
            </DataTable>
          </TabPanel>

          <TabPanel value="deposits">
            <AppListLimitBanner
              :view-key="LIMIT_VIEW_DEP"
              :fetched-count="deposits.length"
              :limit="limitStore.systemLimit"
              @reload="loadDeposits"
            />
            <template v-if="isMobile">
              <AppMobileCardList :items="depositRows" :empty-message="t('bank.deposits_empty')">
                <template #card="{ item: data }">
                  <div class="app-mobile-card-row app-mobile-card-row--between">
                    <span class="app-mobile-card-label">{{ formatDisplayDate(data.date) }}</span>
                    <span class="app-mobile-card-value" style="font-weight:700">{{ formatAmount(data.total_amount) }} €</span>
                  </div>
                  <div class="app-mobile-card-row app-mobile-card-row--between">
                    <Tag :value="t(`bank.deposit_types.${data.type}`)" />
                    <Tag
                      :value="data.confirmed ? t('bank.deposit_status.confirmed') : t('bank.deposit_status.pending')"
                      :severity="data.confirmed ? 'success' : 'warn'"
                    />
                  </div>
                  <div v-if="data.bank_reference" class="app-mobile-card-row">
                    <span class="app-mobile-card-label">{{ t('bank.deposit_bank_ref') }} :</span>
                    <span class="app-mobile-card-value">{{ data.bank_reference }}</span>
                  </div>
                  <div class="app-mobile-card-row">
                    <span class="app-mobile-card-label">{{ t('bank.deposit_cheques') }} :</span>
                    <span class="app-mobile-card-value">{{ data.cheque_count_label }}</span>
                  </div>
                </template>
              </AppMobileCardList>
            </template>
            <DataTable
              v-else
              v-model:filters="depositTableFilters"
              :value="depositRows"
              :loading="loadingDeposits"
              class="app-data-table"
              filter-display="menu"
              striped-rows
              paginator
              :rows="50"
              :rows-per-page-options="[20, 50, 100, 500]"
              :global-filter-fields="[
                'date',
                'type_label',
                'total_amount',
                'bank_reference',
                'cheque_count_label',
              ]"
              data-key="id"
              size="small"
              row-hover
              removable-sort
              @value-change="syncDisplayedDeposits"
            >
              <Column
                field="date"
                :header="t('bank.deposit_date')"
                sortable
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">{{ formatDisplayDate(data.date) }}</template>
                <template #filter="{ filterModel }">
                  <AppDateRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="type_label"
                :header="t('bank.deposit_type')"
                sortable
                filter-field="type"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <Tag :value="t(`bank.deposit_types.${data.type}`)" />
                </template>
                <template #filter="{ filterModel, filterCallback }">
                  <AppFilterMultiSelect
                    v-model="filterModel.value"
                    :options="depositTypeOptions"
                    option-label="label"
                    option-value="value"
                    :placeholder="t('common.all')"
                    display="chip"
                    show-clear
                    :filter-callback="filterCallback"
                  />
                </template>
              </Column>
              <Column
                field="total_amount_value"
                :header="t('bank.deposit_total')"
                class="app-money"
                sortable
                filter-field="total_amount_value"
                data-type="numeric"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">{{ formatAmount(data.total_amount) }}</template>
                <template #filter="{ filterModel }">
                  <AppNumberRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="bank_reference"
                :header="t('bank.deposit_bank_ref')"
                sortable
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #filter="{ filterModel }">
                  <InputText
                    v-model="filterModel.value"
                    :placeholder="t('bank.deposit_bank_ref')"
                  />
                </template>
              </Column>
              <Column
                field="cheque_count_value"
                :header="t('bank.deposit_cheques')"
                sortable
                filter-field="cheque_count_value"
                data-type="numeric"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  {{ data.cheque_count_label }}
                </template>
                <template #filter="{ filterModel }">
                  <AppNumberRangeFilter v-model="filterModel.value" />
                </template>
              </Column>
              <Column
                field="confirmed_label"
                :header="t('bank.deposit_status_col')"
                sortable
                filter-field="confirmed"
                :show-filter-match-modes="false"
                :show-add-button="false"
              >
                <template #body="{ data }">
                  <Tag
                    :value="data.confirmed ? t('bank.deposit_status.confirmed') : t('bank.deposit_status.pending')"
                    :severity="data.confirmed ? 'success' : 'warn'"
                  />
                </template>
                <template #filter="{ filterModel, filterCallback }">
                  <AppFilterMultiSelect
                    v-model="filterModel.value"
                    :options="yesNoOptions"
                    option-label="label"
                    option-value="value"
                    :placeholder="t('common.all')"
                    display="chip"
                    show-clear
                    :filter-callback="filterCallback"
                  />
                </template>
              </Column>
              <template #empty>
                <div class="app-empty-state">{{ t('bank.deposits_empty') }}</div>
              </template>
            </DataTable>
          </TabPanel>
        </TabPanels>
      </Tabs>
    </AppPanel>

    <!-- Dialogs -->
    <BankNewTransactionDialog
      v-model:visible="txDialogVisible"
      :default-bank-account="activeTransactionAccount"
      @saved="loadAll"
    />
    <BankNewTransactionDialog
      v-model:visible="editTransactionDialogVisible"
      :edit-transaction="editingTransaction"
      @saved="loadAll"
    />
    <BankImportStatementDialog
      v-model:visible="importDialogVisible"
      @saved="loadAll"
    />

    <BankClientPaymentDialog
      v-model:visible="clientPaymentDialogVisible"
      :transaction="clientPaymentTransaction"
      @saved="loadAll"
    />
    <BankLinkClientPaymentDialog
      v-model:visible="existingClientPaymentDialogVisible"
      :transaction="existingClientPaymentTransaction"
      @saved="loadAll"
    />
    <BankSupplierPaymentDialog
      v-model:visible="supplierPaymentDialogVisible"
      :transaction="supplierPaymentTransaction"
      @saved="loadAll"
    />
    <BankLinkSupplierPaymentDialog
      v-model:visible="existingSupplierPaymentDialogVisible"
      :transaction="existingSupplierPaymentTransaction"
      @saved="loadAll"
    />
    <BankMergeDepositDialog
      v-model:visible="mergeDepositDialogVisible"
      :transaction="mergeDepositTransaction"
      @saved="loadAll"
    />
    <BankNewDepositDialog
      v-model:visible="depositDialogVisible"
      :payments="undepositedPayments"
      @saved="loadAll"
    />


    <!-- Category edit popover -->
    <Popover ref="categoryEditPopover">
      <div class="bank-category-popover">
        <p class="bank-category-popover__label">{{ t('bank.edit_category_label') }}</p>
        <Select
          v-model="categoryEditValue"
          :options="categoryOptions"
          option-label="label"
          option-value="value"
          size="small"
          style="min-width: 14rem"
        />
        <Button
          :label="t('common.save')"
          size="small"
          class="bank-category-popover__save"
          @click="saveCategoryEdit"
        />
      </div>
    </Popover>

    <ConfirmDialog />

    <!-- Reconcile-before-date popover -->
    <Popover ref="reconcileBeforePopover">
      <div class="bank-reconcile-before-popover">
        <p class="bank-reconcile-before-popover__label">{{ t('bank.reconcile_before_label') }}</p>
        <AppDatePicker v-model="reconcileBeforeDate" show-clear />
        <p v-if="reconcileBeforeDate" class="bank-reconcile-before-popover__count">
          {{ t('bank.reconcile_before_count', { count: reconcileBeforeCount }) }}
        </p>
        <Button
          :label="t('bank.reconcile_before_confirm')"
          size="small"
          severity="success"
          :loading="reconcilingBefore"
          :disabled="!reconcileBeforeDate || reconcileBeforeCount === 0"
          class="bank-reconcile-before-popover__btn"
          @click="reconcileBeforeDateConfirm"
        />
      </div>
    </Popover>
  </AppPage>
</template>

<script setup lang="ts">
import ConfirmDialog from 'primevue/confirmdialog'
import { useConfirm } from 'primevue/useconfirm'
import { useToast } from 'primevue/usetoast'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import InputText from 'primevue/inputtext'
import Popover from 'primevue/popover'
import Select from 'primevue/select'
import Tab from 'primevue/tab'
import TabList from 'primevue/tablist'
import TabPanel from 'primevue/tabpanel'
import TabPanels from 'primevue/tabpanels'
import Tabs from 'primevue/tabs'
import Tag from 'primevue/tag'
import ToggleButton from 'primevue/togglebutton'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import AppDatePicker from '../components/ui/AppDatePicker.vue'
import TrendLineChart, { type TrendLineChartSeries } from '../components/charts/TrendLineChart.vue'
import AppPage from '../components/ui/AppPage.vue'
import AppDateRangeFilter from '../components/ui/AppDateRangeFilter.vue'
import AppFilterMultiSelect from '../components/ui/AppFilterMultiSelect.vue'
import AppNumberRangeFilter from '../components/ui/AppNumberRangeFilter.vue'
import AppPageHeader from '../components/ui/AppPageHeader.vue'
import AppPanel from '../components/ui/AppPanel.vue'
import AppStatCard from '../components/ui/AppStatCard.vue'
import BankNewTransactionDialog from '../components/bank/BankNewTransactionDialog.vue'
import BankImportStatementDialog from '../components/bank/BankImportStatementDialog.vue'
import BankClientPaymentDialog from '../components/bank/BankClientPaymentDialog.vue'
import BankLinkClientPaymentDialog from '../components/bank/BankLinkClientPaymentDialog.vue'
import BankSupplierPaymentDialog from '../components/bank/BankSupplierPaymentDialog.vue'
import BankLinkSupplierPaymentDialog from '../components/bank/BankLinkSupplierPaymentDialog.vue'
import BankMergeDepositDialog from '../components/bank/BankMergeDepositDialog.vue'
import BankNewDepositDialog from '../components/bank/BankNewDepositDialog.vue'
import BankPendingDepositsPanel from '../components/bank/BankPendingDepositsPanel.vue'
import AppMobileCardList from '../components/ui/AppMobileCardList.vue'
import AppListLimitBanner from '../components/ui/AppListLimitBanner.vue'
import AppRowActions, { type RowAction } from '@/components/ui/AppRowActions.vue'
import type { MenuItem } from 'primevue/menuitem'
import {
  getBankBalance,
  getBankFundsChart,
  listDeposits,
  listDepositsWithCount,
  listTransactionsWithCount,
  updateTransaction,
  deleteTransaction,
  unreconcileTransaction,
  canDeleteTransaction,
  reconcileTransactionsBulk,
  type BankTransaction,
  type BankTransactionCategory,
  type BankAccountType,
  type Deposit,
  type FundsChartRow as BankFundsChartRow,
} from '@/api/bank'
import { listPayments, type Payment } from '@/api/payments'
import { useFiscalYearStore } from '@/stores/fiscalYear'
import { useListLimitStore } from '@/stores/listLimit'
import { depositChequeCount } from '@/utils/cheques'
import { formatDisplayDate } from '@/utils/format'
import { getErrorDetail } from '@/utils/errorUtils'
import { useAuthStore } from '@/stores/auth'
import {
  dateRangeFilter,
  inFilter,
  numericRangeFilter,
  textFilter,
  useDataTableFilters,
} from '../composables/useDataTableFilters'
import { useBreakpoints } from '../composables/useBreakpoints'
import { useTableExport, type ExportColumn } from '@/composables/useTableExport'

const { t } = useI18n()
const { isMobile } = useBreakpoints()
const toast = useToast()
const confirm = useConfirm()
const fiscalYearStore = useFiscalYearStore()
const authStore = useAuthStore()
const limitStore = useListLimitStore()
const LIMIT_VIEW_TX = 'bank-transactions'
const LIMIT_VIEW_DEP = 'bank-deposits'
const { exportToExcel } = useTableExport()
const exportColumns: ExportColumn[] = [
  { field: 'date', header: t('bank.tx_date') },
  { field: 'amount_value', header: t('bank.tx_amount') },
  { field: 'description', header: t('bank.tx_description') },
  { field: 'reconciled_with', header: t('bank.tx_reference') },
  { field: 'balance_after_value', header: t('bank.tx_balance_short') },
  { field: 'reconciled_label', header: t('bank.tx_reconciled_short') },
  { field: 'detected_category_label', header: t('bank.tx_category_short') },
  { field: 'source_label', header: t('bank.tx_source_short') },
]
function doExportExcel(): void {
  exportToExcel(displayedTransactions.value, exportColumns, 'bank-transactions-export')
}

// Core bank data
const balance = ref('0')
const balanceEpargne = ref('0')
const fundsChartData = ref<BankFundsChartRow[]>([])
const transactions = ref<BankTransaction[]>([])
const deposits = ref<Deposit[]>([])
const pendingDeposits = ref<Deposit[]>([])
const undepositedPayments = ref<Payment[]>([])
const loadingTx = ref(false)
const loadingDeposits = ref(false)
const route = useRoute()
const activeTab = ref('transactions_courant')
const unreconciledOnly = ref(false)
// Lifts the fiscal-year date filter — statement rows dated outside the selected
// year (or outside every year, right after a rollover) are otherwise invisible.
const showAllHistory = ref(false)

function isTransactionTab(tab: string): boolean {
  return tab === 'transactions_courant' || tab === 'transactions_epargne'
}

const activeTransactionAccount = computed<BankAccountType>(() =>
  activeTab.value === 'transactions_epargne' ? 'epargne' : 'courant',
)

// Bulk reconcile state
const reconcilingAll = ref(false)
const reconcilingBefore = ref(false)
const reconcileBeforeDate = ref<Date | null>(null)

// Category edit state
const categoryEditPopover = ref<InstanceType<typeof Popover> | null>(null)
const reconcileBeforePopover = ref<InstanceType<typeof Popover> | null>(null)
const categoryEditTx = ref<BankTransaction | null>(null)
const categoryEditValue = ref<BankTransactionCategory>('uncategorized')

// Dialog visibility
const txDialogVisible = ref(false)
const importDialogVisible = ref(false)
const depositDialogVisible = ref(false)
const clientPaymentDialogVisible = ref(false)
const existingClientPaymentDialogVisible = ref(false)
const supplierPaymentDialogVisible = ref(false)
const existingSupplierPaymentDialogVisible = ref(false)
const mergeDepositDialogVisible = ref(false)

// Edit/delete state for manual transactions
const editTransactionDialogVisible = ref(false)
const editingTransaction = ref<BankTransaction | null>(null)

// Editing stays reserved to manual rows; deleting also covers directly-imported ones
// (see canDeleteTransaction) — that is how an import duplicate gets removed.
function canEditOrDelete(tx: BankTransaction): boolean {
  return (tx.source === 'manual' || tx.source === 'system_opening') && !tx.reconciled
}

function openEditTransactionDialog(tx: BankTransaction): void {
  editingTransaction.value = tx
  editTransactionDialogVisible.value = true
}

async function deleteTx(tx: BankTransaction): Promise<void> {
  confirm.require({
    message: t('bank.delete_transaction_confirm'),
    header: t('bank.delete_transaction_title'),
    icon: 'pi pi-exclamation-triangle',
    acceptLabel: t('common.delete'),
    rejectLabel: t('common.cancel'),
    acceptSeverity: 'danger',
    accept: async () => {
      try {
        await deleteTransaction(tx.id)
        // Deleting shifts the running balance of every later transaction, so the
        // whole list must be refetched — dropping the row locally would leave
        // stale balances on screen.
        await loadTransactions()
        toast.add({ severity: 'success', summary: t('bank.transaction_deleted'), life: 2000 })
      } catch (err: unknown) {
        toast.add({ severity: 'error', summary: getErrorDetail(err, t('common.error.unknown')), life: 5000 })
      }
    },
  })
}

//: Refusal codes of POST /transactions/{id}/unreconcile, mapped to their i18n key.
const unreconcileErrorMessages: Record<string, string> = {
  NOT_RECONCILED: 'bank.unreconcile_error_not_reconciled',
  RECONCILED_VIA_PAYMENT: 'bank.unreconcile_error_payment',
  RECONCILED_VIA_DEPOSIT: 'bank.unreconcile_error_deposit',
  FISCAL_YEAR_CLOSED: 'bank.unreconcile_error_fiscal_year_closed',
}

function unreconcileErrorSummary(err: unknown): string {
  const code = (
    err as { response?: { data?: { detail?: { code?: string } } } }
  )?.response?.data?.detail?.code
  const key = code ? unreconcileErrorMessages[code] : undefined
  return key ? t(key) : getErrorDetail(err, t('common.error.unknown'))
}

// The interface stays optimistic: only "is it reconciled" gates the action, and the
// server arbitrates the payment / deposit / closed-year cases. Rebuilding that
// reasoning here would let the two drift apart.
async function unreconcileTx(tx: BankTransaction): Promise<void> {
  confirm.require({
    message: t('bank.unreconcile_confirm'),
    header: t('bank.unreconcile_transaction'),
    icon: 'pi pi-exclamation-triangle',
    acceptLabel: t('bank.unreconcile_transaction'),
    rejectLabel: t('common.cancel'),
    accept: async () => {
      try {
        const updated = await unreconcileTransaction(tx.id)
        const original = transactions.value.find((t) => t.id === tx.id)
        if (original) Object.assign(original, updated)
        toast.add({ severity: 'success', summary: t('bank.transaction_unreconciled'), life: 2500 })
      } catch (err: unknown) {
        toast.add({ severity: 'warn', summary: unreconcileErrorSummary(err), life: 6000 })
      }
    },
  })
}

// Selected transactions for dialogs
const clientPaymentTransaction = ref<BankTransaction | null>(null)
const existingClientPaymentTransaction = ref<BankTransaction | null>(null)
const supplierPaymentTransaction = ref<BankTransaction | null>(null)
const existingSupplierPaymentTransaction = ref<BankTransaction | null>(null)
const mergeDepositTransaction = ref<BankTransaction | null>(null)

const sourceOptions = [
  { label: t('bank.sources.manual'), value: 'manual' },
  { label: t('bank.sources.import'), value: 'import' },
  { label: t('bank.sources.import_excel'), value: 'import_excel' },
  { label: t('bank.sources.import_csv'), value: 'import_csv' },
  { label: t('bank.sources.import_ofx'), value: 'import_ofx' },
  { label: t('bank.sources.import_qif'), value: 'import_qif' },
  { label: t('bank.sources.system_opening'), value: 'system_opening' },
]

const categoryOptions = [
  { label: t('bank.categories.customer_payment'), value: 'customer_payment' },
  { label: t('bank.categories.cheque_deposit'), value: 'cheque_deposit' },
  { label: t('bank.categories.cash_deposit'), value: 'cash_deposit' },
  { label: t('bank.categories.supplier_payment'), value: 'supplier_payment' },
  { label: t('bank.categories.salary'), value: 'salary' },
  { label: t('bank.categories.social_charge'), value: 'social_charge' },
  { label: t('bank.categories.bank_fee'), value: 'bank_fee' },
  { label: t('bank.categories.internal_transfer'), value: 'internal_transfer' },
  { label: t('bank.categories.grant'), value: 'grant' },
  { label: t('bank.categories.sepa_debit'), value: 'sepa_debit' },
  { label: t('bank.categories.other_credit'), value: 'other_credit' },
  { label: t('bank.categories.other_debit'), value: 'other_debit' },
  { label: t('bank.categories.uncategorized'), value: 'uncategorized' },
  { label: t('bank.categories.no_entry'), value: 'no_entry' },
]

const yesNoOptions = [
  { label: t('common.yes'), value: true },
  { label: t('common.no'), value: false },
]

const transactionRows = computed(() =>
  transactions.value.map((tx) => ({
    ...tx,
    amount_value: parseFloat(tx.amount),
    balance_after_value: parseFloat(tx.balance_after),
    reconciled_label: tx.reconciled ? t('common.yes') : t('common.no'),
    detected_category_label: t(`bank.categories.${tx.detected_category}`),
    source_label: t(`bank.sources.${tx.source}`),
  })),
)

// Cheque count of a slip (one cheque may settle several invoices); a cash slip has none.
function depositChequeColumn(deposit: Deposit): {
  cheque_count_value: number | null
  cheque_count_label: string
} {
  const count = depositChequeCount(deposit)
  return {
    cheque_count_value: count,
    cheque_count_label: count === null ? '—' : t('bank.deposit_cheques_summary', { count }),
  }
}

const depositRows = computed(() =>
  deposits.value.map((deposit) => ({
    ...deposit,
    type_label: t(`bank.deposit_types.${deposit.type}`),
    total_amount_value: parseFloat(deposit.total_amount),
    ...depositChequeColumn(deposit),
    confirmed_label: deposit.confirmed
      ? t('bank.deposit_status.confirmed')
      : t('bank.deposit_status.pending'),
  })),
)

const {
  filters: transactionTableFilters,
  globalFilter: transactionGlobalFilter,
  displayedRows: displayedTransactions,
  hasActiveFilters: transactionHasActiveFilters,
  resetFilters: resetTransactionFilters,
  syncDisplayedRows: syncDisplayedTransactions,
} = useDataTableFilters(transactionRows, {
  global: textFilter(''),
  date: dateRangeFilter(),
  amount_value: numericRangeFilter(),
  description: textFilter(),
  reconciled_with: textFilter(),
  balance_after_value: numericRangeFilter(),
  reconciled: inFilter(),
  detected_category: inFilter(),
  source: inFilter(),
})

const {
  filters: depositTableFilters,
  globalFilter: depositGlobalFilter,
  displayedRows: displayedDeposits,
  hasActiveFilters: depositHasActiveFilters,
  resetFilters: resetDepositFilters,
  syncDisplayedRows: syncDisplayedDeposits,
} = useDataTableFilters(depositRows, {
  global: textFilter(''),
  date: dateRangeFilter(),
  type: inFilter(),
  total_amount_value: numericRangeFilter(),
  bank_reference: textFilter(),
  cheque_count_value: numericRangeFilter(),
  confirmed: inFilter(),
})

const activeGlobalFilter = computed({
  get: () =>
    isTransactionTab(activeTab.value) ? transactionGlobalFilter.value : depositGlobalFilter.value,
  set: (value: string) => {
    if (isTransactionTab(activeTab.value)) {
      transactionGlobalFilter.value = value
    } else {
      depositGlobalFilter.value = value
    }
  },
})

const activeHasFilters = computed(() =>
  isTransactionTab(activeTab.value)
    ? transactionHasActiveFilters.value
    : depositHasActiveFilters.value,
)

function pickLatestVisibleBalanceAfter(
  rows: Array<{ id: number; date: string; balance_after: string }>,
): string | null {
  if (rows.length === 0) return null
  const latestRow = rows.reduce((latest, current) => {
    if (current.date > latest.date) return current
    if (current.date === latest.date && current.id > latest.id) return current
    return latest
  })
  return latestRow.balance_after
}

const scopedBalance = computed(() => pickLatestVisibleBalanceAfter(displayedTransactions.value))
const displayBalanceValue = computed(() => formatAmount(scopedBalance.value ?? balance.value))
const selectedPeriodLabel = computed(
  () => fiscalYearStore.selectedFiscalYear?.name ?? t('app.all_fiscal_years'),
)
const currentBalanceCaption = computed(() =>
  transactionHasActiveFilters.value || fiscalYearStore.selectedFiscalYear
    ? t('bank.metrics.visible_scope_caption')
    : t('bank.metrics.current_balance_caption'),
)
const displayedPeriodVariation = computed(() =>
  displayedTransactions.value.reduce(
    (total, tx) => total + parseFloat(tx.amount),
    0,
  ),
)
const displayedPeriodVariationTone = computed(() => {
  if (displayedPeriodVariation.value > 0) return 'success'
  if (displayedPeriodVariation.value < 0) return 'danger'
  return 'warn'
})
const periodVariationCaption = computed(() =>
  transactionHasActiveFilters.value
    ? t('bank.metrics.visible_scope_caption')
    : t('bank.metrics.period_variation_caption', { period: selectedPeriodLabel.value }),
)
const fundsChartSeries = computed<TrendLineChartSeries[]>(() => [
  { key: 'total', label: t('bank.funds_chart_total'), color: '#0f766e', fill: true },
  { key: 'current_account', label: t('bank.funds_chart_current_account'), color: '#2563eb' },
  { key: 'savings_account', label: t('bank.funds_chart_savings_account'), color: '#ea580c', dashed: true },
])

function formatAmount(value: string | number): string {
  return `${parseFloat(String(value)).toFixed(2)} €`
}

function formatSignedAmount(value: number): string {
  return value > 0 ? `+${formatAmount(value)}` : formatAmount(value)
}

function resetActiveFilters() {
  if (isTransactionTab(activeTab.value)) {
    resetTransactionFilters()
  } else {
    resetDepositFilters()
  }
}

function canCreateClientPayment(tx: BankTransaction): boolean {
  return (
    !tx.reconciled &&
    parseFloat(tx.amount) > 0 &&
    ['customer_payment', 'other_credit'].includes(tx.detected_category)
  )
}

function canLinkExistingClientPayment(tx: BankTransaction): boolean {
  return canCreateClientPayment(tx)
}

function canCreateSupplierPayment(tx: BankTransaction): boolean {
  return (
    !tx.reconciled &&
    parseFloat(tx.amount) < 0 &&
    ['supplier_payment', 'other_debit'].includes(tx.detected_category)
  )
}

function canLinkExistingSupplierPayment(tx: BankTransaction): boolean {
  return canCreateSupplierPayment(tx)
}

// A statement row crediting a deposit Solde already recorded: the automatic merge
// at import time missed it (slip confirmed too late), so both lines are still there.
function canMergeDeposit(tx: BankTransaction): boolean {
  return (
    !tx.reconciled &&
    parseFloat(tx.amount) > 0 &&
    ['cheque_deposit', 'cash_deposit'].includes(tx.detected_category) &&
    !['manual', 'system_opening'].includes(tx.source)
  )
}

// Contextual non-destructive actions available for a transaction, in priority order.
function txAvailableActions(tx: BankTransaction): RowAction[] {
  const acts: RowAction[] = []
  if (canCreateClientPayment(tx))
    acts.push({ key: 'create-client', label: t('bank.create_client_payment'), icon: 'pi pi-wallet', severity: 'secondary', command: () => openClientPaymentDialog(tx) })
  if (canCreateSupplierPayment(tx))
    acts.push({ key: 'create-supplier', label: t('bank.create_supplier_payment'), icon: 'pi pi-arrow-up-right', severity: 'secondary', command: () => openSupplierPaymentDialog(tx) })
  if (canLinkExistingClientPayment(tx))
    acts.push({ key: 'link-client', label: t('bank.link_client_payment'), icon: 'pi pi-link', severity: 'secondary', command: () => openExistingClientPaymentDialog(tx) })
  if (canLinkExistingSupplierPayment(tx))
    acts.push({ key: 'link-supplier', label: t('bank.link_supplier_payment'), icon: 'pi pi-link', severity: 'secondary', command: () => openExistingSupplierPaymentDialog(tx) })
  if (canMergeDeposit(tx))
    acts.push({ key: 'merge-deposit', label: t('bank.merge_deposit'), icon: 'pi pi-link', severity: 'secondary', command: () => openMergeDepositDialog(tx) })
  if (canEditOrDelete(tx))
    acts.push({ key: 'edit', label: t('bank.edit_transaction'), icon: 'pi pi-pencil', severity: 'secondary', command: () => openEditTransactionDialog(tx) })
  return acts
}

function txPrimaryAction(tx: BankTransaction): RowAction | null {
  return txAvailableActions(tx)[0] ?? null
}

function txMenuItems(tx: BankTransaction): MenuItem[] {
  const [, ...rest] = txAvailableActions(tx)
  const items: MenuItem[] = rest.map((a) => ({ label: a.label, icon: a.icon, command: a.command }))
  if (tx.reconciled) {
    if (items.length) items.push({ separator: true })
    items.push({ label: t('bank.unreconcile_transaction'), icon: 'pi pi-undo', command: () => unreconcileTx(tx) })
  }
  if (canDeleteTransaction(tx)) {
    if (items.length) items.push({ separator: true })
    items.push({ label: t('bank.delete_transaction'), icon: 'pi pi-trash', class: 'app-row-actions-danger', command: () => deleteTx(tx) })
  }
  return items
}

// Categories whose direct reconciliation generates no accounting entry although the
// line is usually an invoice settlement: reconciling one silently leaves the money
// out of the books, so the gesture asks first and points to the payment actions.
const NO_ENTRY_RISK_CATEGORIES: BankTransactionCategory[] = [
  'other_credit',
  'other_debit',
  'customer_payment',
  'supplier_payment',
]

function confirmReconcile(txs: BankTransaction[], proceed: () => Promise<void>): void {
  const risky = txs.filter((tx) => NO_ENTRY_RISK_CATEGORIES.includes(tx.detected_category))
  const [single] = risky
  if (!single) {
    void proceed()
    return
  }
  confirm.require({
    header: t('bank.reconcile_no_entry_header'),
    message:
      txs.length === 1
        ? t('bank.reconcile_no_entry_single', {
            category: t(`bank.categories.${single.detected_category}`),
          })
        : t('bank.reconcile_no_entry_bulk', { count: risky.length }),
    icon: 'pi pi-exclamation-triangle',
    acceptLabel: t('bank.reconcile_anyway'),
    rejectLabel: t('common.cancel'),
    accept: proceed,
  })
}

function reconcile(tx: BankTransaction): void {
  confirmReconcile([tx], () => doReconcile(tx))
}

async function doReconcile(tx: BankTransaction): Promise<void> {
  try {
    await reconcileTransactionsBulk([tx.id])
    if (unreconciledOnly.value) {
      transactions.value = transactions.value.filter((t) => t.id !== tx.id)
    } else {
      const original = transactions.value.find((t) => t.id === tx.id)
      if (original) {
        original.reconciled = true
        // A direct reconciliation is exactly what freezes the category.
        original.category_locked = true
      }
    }
  } catch (err: unknown) {
    toast.add({ severity: 'error', summary: getErrorDetail(err, t('common.error.unknown')), life: 5000 })
  }
}

// The category of a directly reconciled transaction is locked server-side
// (BANK_TRANSACTION_RECONCILED_LOCKED, rule in is_category_locked): the button turns
// into a padlock that explains the way out instead of opening an editor whose save is
// bound to fail.
function categoryEditIcon(tx: BankTransaction): string {
  return tx.category_locked ? 'pi pi-lock' : 'pi pi-pencil'
}

function categoryLockedMessage(): string {
  return authStore.isTresorier
    ? t('bank.category_locked_tresorier')
    : t('bank.category_locked_secretaire')
}

function categoryEditTitle(tx: BankTransaction): string {
  return tx.category_locked ? categoryLockedMessage() : t('bank.edit_category_label')
}

function openCategoryEdit(event: Event, tx: BankTransaction): void {
  if (tx.category_locked) {
    toast.add({ severity: 'info', summary: categoryLockedMessage(), life: 6000 })
    return
  }
  categoryEditTx.value = tx
  categoryEditValue.value = tx.detected_category
  categoryEditPopover.value?.show(event)
}

async function saveCategoryEdit(): Promise<void> {
  if (!categoryEditTx.value) return
  try {
    await updateTransaction(categoryEditTx.value.id, { detected_category: categoryEditValue.value })
    const original = transactions.value.find((t) => t.id === categoryEditTx.value!.id)
    if (original) original.detected_category = categoryEditValue.value
    categoryEditPopover.value?.hide()
    toast.add({ severity: 'success', summary: t('bank.category_updated'), life: 2000 })
  } catch (err: unknown) {
    toast.add({ severity: 'error', summary: getErrorDetail(err, t('common.error.unknown')), life: 5000 })
  }
}

function openReconcileBeforePopover(event: Event): void {
  reconcileBeforePopover.value?.show(event)
}

// A provisional deposit line is reconciled by attaching its statement row to it,
// never on its own (PROVISIONAL_DEPOSIT_LINE server-side): bulk actions skip it.
function isDirectlyReconcilable(tx: BankTransaction): boolean {
  return !tx.reconciled && !tx.provisional_deposit
}

const unreconciledVisibleCount = computed(
  () => transactions.value.filter(isDirectlyReconcilable).length,
)

function toLocalDateString(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

const reconcileBeforeCount = computed(() => {
  if (!reconcileBeforeDate.value) return 0
  const cutoff = toLocalDateString(reconcileBeforeDate.value)
  return transactions.value.filter((tx) => isDirectlyReconcilable(tx) && tx.date <= cutoff).length
})

function reconcileAllVisible(): void {
  const txs = transactions.value.filter(isDirectlyReconcilable)
  if (txs.length === 0) return
  confirmReconcile(txs, () => doReconcileAll(txs.map((tx) => tx.id)))
}

async function doReconcileAll(ids: number[]): Promise<void> {
  reconcilingAll.value = true
  try {
    const count = await reconcileTransactionsBulk(ids)
    toast.add({
      severity: 'success',
      summary: t('bank.reconcile_all_success', { count }),
      life: 3000,
    })
    await loadTransactions()
  } catch (err: unknown) {
    toast.add({ severity: 'error', summary: getErrorDetail(err, t('common.error.unknown')), life: 5000 })
  } finally {
    reconcilingAll.value = false
  }
}

function reconcileBeforeDateConfirm(): void {
  if (!reconcileBeforeDate.value) return
  const cutoff = toLocalDateString(reconcileBeforeDate.value)
  const txs = transactions.value.filter((tx) => isDirectlyReconcilable(tx) && tx.date <= cutoff)
  if (txs.length === 0) {
    reconcileBeforePopover.value?.hide()
    return
  }
  confirmReconcile(txs, () => doReconcileBefore(txs.map((tx) => tx.id)))
}

async function doReconcileBefore(ids: number[]): Promise<void> {
  reconcilingBefore.value = true
  try {
    const count = await reconcileTransactionsBulk(ids)
    toast.add({
      severity: 'success',
      summary: t('bank.reconcile_all_success', { count }),
      life: 3000,
    })
    reconcileBeforePopover.value?.hide()
    reconcileBeforeDate.value = null
    await loadTransactions()
  } catch (err: unknown) {
    toast.add({ severity: 'error', summary: getErrorDetail(err, t('common.error.unknown')), life: 5000 })
  } finally {
    reconcilingBefore.value = false
  }
}

function openClientPaymentDialog(tx: BankTransaction): void {
  clientPaymentTransaction.value = tx
  clientPaymentDialogVisible.value = true
}

function openExistingClientPaymentDialog(tx: BankTransaction): void {
  existingClientPaymentTransaction.value = tx
  existingClientPaymentDialogVisible.value = true
}

function openSupplierPaymentDialog(tx: BankTransaction): void {
  supplierPaymentTransaction.value = tx
  supplierPaymentDialogVisible.value = true
}

function openExistingSupplierPaymentDialog(tx: BankTransaction): void {
  existingSupplierPaymentTransaction.value = tx
  existingSupplierPaymentDialogVisible.value = true
}

function openMergeDepositDialog(tx: BankTransaction): void {
  mergeDepositTransaction.value = tx
  mergeDepositDialogVisible.value = true
}

async function openDepositDialog(): Promise<void> {
  undepositedPayments.value = await listPayments({
    invoice_type: 'client',
    undeposited_only: true,
    from_date: fiscalYearStore.selectedFiscalYear?.start_date,
    to_date: fiscalYearStore.selectedFiscalYear?.end_date,
  })
  depositDialogVisible.value = true
}

async function loadTransactions(): Promise<void> {
  loadingTx.value = true
  try {
    const dateFilter = showAllHistory.value
      ? {}
      : {
          from_date: fiscalYearStore.selectedFiscalYear?.start_date,
          to_date: fiscalYearStore.selectedFiscalYear?.end_date,
        }
    const { items, total } = await listTransactionsWithCount({
      ...dateFilter,
      unreconciled_only: unreconciledOnly.value,
      bank_account: activeTransactionAccount.value,
      limit: limitStore.requestLimit(LIMIT_VIEW_TX),
    })
    limitStore.setTotalCount(LIMIT_VIEW_TX, total)
    transactions.value = items
  } catch (err: unknown) {
    toast.add({ severity: 'error', summary: getErrorDetail(err, t('common.error.unknown')), life: 5000 })
  } finally {
    loadingTx.value = false
  }
}

async function loadDeposits(): Promise<void> {
  loadingDeposits.value = true
  try {
    const [allResult, pending] = await Promise.all([
      listDepositsWithCount({
        ...(showAllHistory.value
          ? {}
          : {
              from_date: fiscalYearStore.selectedFiscalYear?.start_date,
              to_date: fiscalYearStore.selectedFiscalYear?.end_date,
            }),
        limit: limitStore.requestLimit(LIMIT_VIEW_DEP),
      }),
      listDeposits({ confirmed: false }),
    ])
    limitStore.setTotalCount(LIMIT_VIEW_DEP, allResult.total)
    deposits.value = allResult.items
    pendingDeposits.value = pending
  } catch (err: unknown) {
    toast.add({ severity: 'error', summary: getErrorDetail(err, t('common.error.unknown')), life: 5000 })
  } finally {
    loadingDeposits.value = false
  }
}

async function loadFundsChart(): Promise<void> {
  try {
    fundsChartData.value = await getBankFundsChart(6)
  } catch {
    fundsChartData.value = []
  }
}

async function loadAll(): Promise<void> {
  const [b] = await Promise.all([
    getBankBalance(),
    loadTransactions(),
    loadDeposits(),
    loadFundsChart(),
  ])
  balance.value = b.balance
  balanceEpargne.value = b.balance_epargne
}

watch(
  activeTab,
  (newTab, oldTab) => {
    if (isTransactionTab(newTab) && newTab !== oldTab) {
      void loadTransactions()
    }
  },
)

watch(
  () => fiscalYearStore.selectedFiscalYearId,
  (newId, oldId) => {
    if (!fiscalYearStore.initialized || newId === oldId) return
    void loadAll()
  },
)

onMounted(async () => {
  // Deep link from the dashboard worklist ("À rapprocher") preselects the
  // unreconciled-only filter so the user lands on exactly what needs action.
  if (route.query.reconcile === '1') {
    unreconciledOnly.value = true
  }
  await Promise.all([fiscalYearStore.initialize(), limitStore.init()])
  await loadAll()
})
</script>

<style scoped>
.bank-chart-panel__intro {
  margin: 0 0 var(--app-space-4);
  color: var(--p-text-muted-color);
}

/* Modest floors only: the table is width:100% (see main.css), so these text
   columns absorb spare width on wide screens and stay readable; the small
   min-width keeps them from collapsing to a vertical sliver on narrow ones,
   where the table-level horizontal scroll takes over. */
:deep(.bank-table__description) {
  min-width: 11rem;
}

:deep(.bank-table__reference) {
  min-width: 7rem;
  /* break-word over anywhere: only wrap long tokens (refs/IBANs) when they
     overflow, preserving legibility/copyability. PrimeVue's native horizontal
     scroll covers the rare too-narrow case. */
  overflow-wrap: break-word;
}

:deep(.bank-table__amount) {
  width: 8rem;
}

:deep(.bank-table__balance) {
  width: 6.5rem;
}

:deep(.bank-table__reconciled) {
  width: 8rem;
}

:deep(.bank-table__category) {
  width: 10rem;
}

:deep(.bank-table__source) {
  width: 5.25rem;
}

:deep(.bank-detected-category-tag) {
  border: 1px solid color-mix(in srgb, var(--app-surface-border) 82%, transparent 18%);
  background: color-mix(in srgb, var(--app-surface-muted) 84%, var(--app-surface-bg) 16%);
  color: color-mix(in srgb, var(--p-text-muted-color) 78%, var(--p-text-color) 22%);
}

:deep(.bank-detected-category-tag .p-tag-label) {
  white-space: nowrap;
  font-size: 0.78rem;
  line-height: 1;
}

:global(html.dark-mode) .bank-detected-category-tag {
  color: color-mix(in srgb, var(--p-surface-100) 82%, var(--p-text-color) 18%);
  border-color: color-mix(in srgb, var(--app-surface-border) 70%, transparent 30%);
  background: color-mix(in srgb, var(--app-surface-muted) 70%, var(--app-surface-bg) 30%);
}

.bank-positive {
  color: var(--p-green-600);
}

.bank-negative {
  color: var(--p-red-500);
}

.bank-panel-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--app-space-2);
  margin-bottom: var(--app-space-4);
}

.bank-category-cell {
  display: flex;
  align-items: center;
  gap: var(--app-space-1);
}

:deep(.bank-category-edit-btn) {
  width: 1.5rem;
  height: 1.5rem;
  padding: 0;
  flex-shrink: 0;
}

:deep(.bank-reconcile-btn) {
  white-space: nowrap;
  font-size: 0.78rem;
  padding-block: 0.2rem;
}

:deep(.bank-reconciled-tag) {
  font-size: 0.78rem;
}

.bank-category-popover {
  display: flex;
  flex-direction: column;
  gap: var(--app-space-3);
  padding: var(--app-space-2);
}

.bank-category-popover__label {
  margin: 0;
  font-size: 0.875rem;
  font-weight: 500;
  color: var(--p-text-muted-color);
}

.bank-category-popover__save {
  align-self: flex-end;
}

.bank-reconcile-before-popover {
  display: flex;
  flex-direction: column;
  gap: var(--app-space-3);
  padding: var(--app-space-2);
  min-width: 18rem;
}

.bank-reconcile-before-popover__label {
  margin: 0;
  font-size: 0.875rem;
  font-weight: 500;
  color: var(--p-text-muted-color);
}

.bank-reconcile-before-popover__count {
  margin: 0;
  font-size: 0.85rem;
  color: var(--p-text-color);
}

.bank-reconcile-before-popover__btn {
  align-self: flex-end;
}

:deep(.p-tabpanels) {
  padding-inline: 0;
  padding-bottom: 0;
}

</style>
