/**
 * Infrastructure state store using Zustand.
 * T133 [US3] - Infrastructure state management.
 */

import { create } from "zustand";

import {
  DriftCheckResult,
  ExportRecord,
  InfrastructureDashboard,
  InfrastructureState,
  infrastructureService,
} from "@/services/infrastructure";

interface InfrastructureStoreState {
  // State data
  states: InfrastructureState[];
  dashboard: InfrastructureDashboard | null;
  exports: ExportRecord[];
  driftResults: Map<string, DriftCheckResult>;

  // Loading states
  isLoading: boolean;
  isSyncing: boolean;
  isExporting: boolean;

  // Error state
  error: string | null;

  // Actions
  fetchStates: (provider?: string) => Promise<void>;
  fetchDashboard: () => Promise<void>;
  syncInfrastructure: (deploymentIds?: string[], force?: boolean) => Promise<void>;
  checkDrift: (deploymentId: string) => Promise<DriftCheckResult>;
  exportInfrastructure: (
    format: "json" | "yaml" | "csv" | "terraform",
    deploymentIds?: string[]
  ) => Promise<string>;
  fetchExports: () => Promise<void>;
  downloadExport: (exportId: string) => Promise<void>;
  deleteExport: (exportId: string) => Promise<void>;
  clearError: () => void;
}

export const useInfrastructureStore = create<InfrastructureStoreState>((set, get) => ({
  // Initial state
  states: [],
  dashboard: null,
  exports: [],
  driftResults: new Map(),
  isLoading: false,
  isSyncing: false,
  isExporting: false,
  error: null,

  // Fetch infrastructure states
  fetchStates: async (provider?: string) => {
    set({ isLoading: true, error: null });
    try {
      const states = await infrastructureService.getStates(provider);
      set({ states, isLoading: false });
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : "Failed to fetch infrastructure states",
        isLoading: false,
      });
    }
  },

  // Fetch dashboard summary
  fetchDashboard: async () => {
    set({ isLoading: true, error: null });
    try {
      const dashboard = await infrastructureService.getSummary();
      set({ dashboard, isLoading: false });
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : "Failed to fetch dashboard",
        isLoading: false,
      });
    }
  },

  // Sync infrastructure
  syncInfrastructure: async (deploymentIds?: string[], force = false) => {
    set({ isSyncing: true, error: null });
    try {
      await infrastructureService.sync({ deployment_ids: deploymentIds, force });
      // Refresh states after sync
      await get().fetchStates();
      await get().fetchDashboard();
      set({ isSyncing: false });
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : "Sync failed",
        isSyncing: false,
      });
      throw err;
    }
  },

  // Check drift for deployment
  checkDrift: async (deploymentId: string) => {
    try {
      const result = await infrastructureService.checkDrift(deploymentId);
      set((state) => ({
        driftResults: new Map(state.driftResults).set(deploymentId, result),
      }));
      return result;
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : "Drift check failed",
      });
      throw err;
    }
  },

  // Export infrastructure
  exportInfrastructure: async (format, deploymentIds) => {
    set({ isExporting: true, error: null });
    try {
      const response = await infrastructureService.export({
        format,
        deployment_ids: deploymentIds,
      });
      set({ isExporting: false });
      // Refresh exports list
      await get().fetchExports();
      return response.export_url;
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : "Export failed",
        isExporting: false,
      });
      throw err;
    }
  },

  // Fetch exports list
  fetchExports: async () => {
    try {
      const exports = await infrastructureService.listExports();
      set({ exports });
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : "Failed to fetch exports",
      });
    }
  },

  // Download export
  downloadExport: async (exportId: string) => {
    try {
      const blob = await infrastructureService.downloadExport(exportId);
      // Create download link
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `infrastructure-export-${exportId}.json`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : "Download failed",
      });
      throw err;
    }
  },

  // Delete export
  deleteExport: async (exportId: string) => {
    try {
      await infrastructureService.deleteExport(exportId);
      set((state) => ({
        exports: state.exports.filter((e) => e.id !== exportId),
      }));
    } catch (err) {
      set({
        error: err instanceof Error ? err.message : "Delete failed",
      });
      throw err;
    }
  },

  // Clear error
  clearError: () => set({ error: null }),
}));
