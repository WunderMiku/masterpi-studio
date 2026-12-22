import React, { useState } from 'react';
import { X } from 'lucide-react';
import { TopBar } from './components/TopBar';
import { WifiModal } from './components/WifiModal';
import { useMasterPi } from './hooks/useMasterPi';
import type { WorkspaceTab } from './types';
import { CustomProgramsView } from './views/CustomProgramsView';
import { DocsView } from './views/DocsView';
import { MissionsView } from './views/MissionsView';
import { StockModesView } from './views/StockModesView';
import { TeleopView } from './views/TeleopView';

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('teleop');
  const [wifiModalOpen, setWifiModalOpen] = useState(false);

  const {
    status,
    wsConnected,
    logs,
    ultrasonicHistory,
    toasts,
    pushToast,
    dismissToast,
    clearLogs,
    refreshStatus,
    triggerEstop,
    clearEstop,
  } = useMasterPi();

  return (
    <div className="min-h-[100dvh] bg-[#F8F9FA] text-[#202124] flex flex-col">
      {/* Single-line Google Airy Top Navigation & Telemetry Bar */}
      <TopBar
        status={status}
        wsConnected={wsConnected}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        onTriggerEstop={triggerEstop}
        onClearEstop={clearEstop}
        onOpenWifiModal={() => setWifiModalOpen(true)}
        onRefreshStatus={refreshStatus}
        onNotify={pushToast}
      />

      {/* Spacious Centered Workspace Canvas */}
      <main className="flex-1 w-full px-4 sm:px-6 lg:px-8 py-6 lg:py-7 overflow-x-hidden">
        <div className="mx-auto max-w-[1360px]">
          {activeTab === 'teleop' && (
            <TeleopView
              status={status}
              ultrasonicHistory={ultrasonicHistory}
              onNotify={pushToast}
            />
          )}
          {activeTab === 'missions' && (
            <MissionsView
              status={status}
              logs={logs}
              onClearLogs={clearLogs}
              onRefreshStatus={refreshStatus}
              onNotify={pushToast}
            />
          )}
          {activeTab === 'stock' && (
            <StockModesView
              status={status}
              onRefreshStatus={refreshStatus}
              onNotify={pushToast}
            />
          )}
          {activeTab === 'programs' && (
            <CustomProgramsView
              status={status}
              logs={logs}
              onClearLogs={clearLogs}
              onRefreshStatus={refreshStatus}
              onNotify={pushToast}
            />
          )}
          {activeTab === 'docs' && <DocsView onNotify={pushToast} />}
        </div>
      </main>

      {/* Wi-Fi Provision & Reset Modal */}
      <WifiModal
        open={wifiModalOpen}
        defaultHost={status.host}
        onClose={() => setWifiModalOpen(false)}
        onNotify={pushToast}
      />

      {/* Quiet Floating Snackbars (Google Material 3 style) */}
      {toasts.length > 0 && (
        <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2.5 max-w-sm">
          {toasts.map((t) => {
            const dot =
              t.level === 'error'
                ? 'bg-[#D93025]'
                : t.level === 'warn'
                  ? 'bg-[#D97706]'
                  : t.level === 'success'
                    ? 'bg-[#188038]'
                    : 'bg-[#1A73E8]';
            return (
              <div
                key={t.id}
                className="g-popover flex items-center justify-between gap-3 rounded-2xl px-4 py-3 text-[13px] text-[#202124]"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <span className={`h-2 w-2 rounded-full shrink-0 ${dot}`} />
                  <span className="leading-snug">{t.message}</span>
                </div>
                <button
                  type="button"
                  onClick={() => dismissToast(t.id)}
                  aria-label="关闭通知"
                  className="shrink-0 rounded-full p-1 text-[#5F6368] hover:bg-[#F1F3F4] hover:text-[#202124] transition-colors"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default App;
