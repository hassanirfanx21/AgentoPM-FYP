// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Pop-up where the PM sets pairwise priorities (reach vs impact...) and sees the resulting
//       weights and consistency.
// WHY: Makes ranking adjustable and the maths visible.
// WORKS WITH: POST /pipeline/ahp/*.
// ───────────────────────────────────────────────────────────────────────────────────────────────
'use client';

/**
 * AHPPreferenceModal.tsx — Module 4: Analytic Hierarchy Process (AHP) Interactive Tuner
 * ==============================================================================
 * Lead Owner: Muneeb Rifaq (Frontend/HCI Lead) & Hassan Irfan (AI/LLM Lead)
 * Subsystem: Web Console HCI & Dynamic Decision Support
 * Alignment: AgentoPM FYDP-I Proposal (Oct 2026)
 * ==============================================================================
 */

import React, { useState, useEffect } from 'react';
import { AHPMatrixInput, AHPWeights } from '../lib/types';
import { calculateAHPWeights, reprioritizeWithAHP } from '../lib/api';
import { errorMessage } from '../lib/http';
import InfoTip from './InfoTip';
import { GLOSSARY } from '../lib/glossary';

interface AHPPreferenceModalProps {
  isOpen: boolean;
  onClose: () => void;
  runId: string;
  onWeightsApplied?: (weights: AHPWeights) => void;
}

export default function AHPPreferenceModal({
  isOpen,
  onClose,
  runId,
  onWeightsApplied
}: AHPPreferenceModalProps) {
  const [matrix, setMatrix] = useState<AHPMatrixInput>({
    reach_vs_impact: 0.67,
    reach_vs_confidence: 1.5,
    reach_vs_effort: 1.5,
    impact_vs_confidence: 2.0,
    impact_vs_effort: 2.0,
    confidence_vs_effort: 1.0,
  });

  const [weights, setWeights] = useState<AHPWeights | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [applying, setApplying] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string>('');
  const [isError, setIsError] = useState<boolean>(false);

  // Escape closes the dialog (keyboard users)
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape' && !applying) onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  // Fetch weights when modal opens or pairwise values change
  useEffect(() => {
    if (!isOpen) return;
    let isSubscribed = true;

    async function updateWeights() {
      setLoading(true);
      try {
        const res = await calculateAHPWeights(matrix);
        if (isSubscribed) {
          setWeights(res);
        }
      } catch (err) {
        if (isSubscribed) { setIsError(true); setStatusMsg(errorMessage(err, 'Could not calculate the weights.')); }
      } finally {
        if (isSubscribed) setLoading(false);
      }
    }

    updateWeights();
    return () => {
      isSubscribed = false;
    };
  }, [isOpen, matrix]);

  if (!isOpen) return null;

  const handleSliderChange = (key: keyof AHPMatrixInput, value: number) => {
    setMatrix((prev) => ({
      ...prev,
      [key]: value,
    }));
  };

  const handleApply = async () => {
    setApplying(true);
    setStatusMsg('');
    try {
      const res = await reprioritizeWithAHP(runId, matrix);
      if (res && weights && onWeightsApplied) {
        onWeightsApplied(weights);
      }
      setIsError(false);
      setStatusMsg('Done. The backlog has been re-ranked with your priorities.');
      setTimeout(() => {
        onClose();
      }, 1200);
    } catch (err) {
      setIsError(true);
      setStatusMsg(errorMessage(err, 'The backlog could not be re-ranked. Nothing was changed.'));
    } finally {
      setApplying(false);
    }
  };

  const PAIRWISE_CONFIG: {
    key: keyof AHPMatrixInput;
    labelA: string;
    labelB: string;
    description: string;
  }[] = [
    {
      key: 'reach_vs_impact',
      labelA: 'Customer Reach',
      labelB: 'Business Impact',
      description: 'Preference between broad user volume vs. deep critical workflow impact',
    },
    {
      key: 'reach_vs_confidence',
      labelA: 'Customer Reach',
      labelB: 'Evidence Confidence',
      description: 'Preference between wide user complaints vs. proven multi-modal data certainty',
    },
    {
      key: 'reach_vs_effort',
      labelA: 'Customer Reach',
      labelB: 'Implementation Feasibility',
      description: 'Preference between addressing many users vs. delivering fast low-effort wins',
    },
    {
      key: 'impact_vs_confidence',
      labelA: 'Business Impact',
      labelB: 'Evidence Confidence',
      description: 'Preference between high strategic revenue value vs. bulletproof evidentiary certainty',
    },
    {
      key: 'impact_vs_effort',
      labelA: 'Business Impact',
      labelB: 'Implementation Feasibility',
      description: 'Preference between major transformative features vs. low engineering story points',
    },
    {
      key: 'confidence_vs_effort',
      labelA: 'Evidence Confidence',
      labelB: 'Implementation Feasibility',
      description: 'Preference between verified user evidence vs. quick architectural turnaround',
    },
  ];

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="ahp-title" className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <div className="relative w-full max-w-3xl rounded-2xl bg-slate-900 border border-slate-700/80 shadow-2xl p-6 overflow-hidden flex flex-col max-h-[90vh]">
        {/* Modal Header */}
        <div className="flex items-start justify-between border-b border-slate-800 pb-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xl" aria-hidden>⚖️</span>
              <h2 id="ahp-title" className="text-lg font-bold text-white tracking-wide">
                Adjust what matters most
              </h2>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Compare the criteria two at a time. The tool turns your answers into weights (Analytic Hierarchy Process) and re-ranks the backlog. It only changes the order, never the evidence. (Most people just pick a preset when starting a run; this is the detailed version. Four criteria need 6 comparisons: every pair once.)
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-lg p-2 text-slate-300 hover:bg-slate-800 hover:text-white transition"
          >
            ✕
          </button>
        </div>

        {/* Content Body */}
        <div className="flex-1 overflow-y-auto py-4 space-y-6 pr-1">
          {/* Real-time Derived Weights & Consistency */}
          <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4">
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                How much each criterion will count<InfoTip title={GLOSSARY.weights.title}>{GLOSSARY.weights.body}</InfoTip>
              </span>
              {weights && (
                <div className="flex items-center gap-2">
                  <span
                    className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium border ${
                      weights.is_consistent
                        ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                        : 'bg-amber-500/10 text-amber-400 border-amber-500/30'
                    }`}
                  >
                    {weights.is_consistent ? '● Answers are consistent' : '▲ Some answers contradict each other'} ({(weights.consistency_ratio * 100).toFixed(0)}%)
                  </span>
                </div>
              )}
            </div>

            {/* Weights Bar Grid */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5 text-center">
                <span className="text-xs text-slate-400 block font-medium">Reach Weight</span>
                <span className="text-lg font-bold text-indigo-400">
                  {weights ? `${(weights.reach_weight * 100).toFixed(1)}%` : '--'}
                </span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5 text-center">
                <span className="text-xs text-slate-400 block font-medium">Impact Weight</span>
                <span className="text-lg font-bold text-emerald-400">
                  {weights ? `${(weights.impact_weight * 100).toFixed(1)}%` : '--'}
                </span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5 text-center">
                <span className="text-xs text-slate-400 block font-medium">Confidence Weight</span>
                <span className="text-lg font-bold text-sky-400">
                  {weights ? `${(weights.confidence_weight * 100).toFixed(1)}%` : '--'}
                </span>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5 text-center">
                <span className="text-xs text-slate-400 block font-medium">Feasibility / Effort</span>
                <span className="text-lg font-bold text-amber-400">
                  {weights ? `${(weights.effort_weight * 100).toFixed(1)}%` : '--'}
                </span>
              </div>
            </div>

            {weights?.consistency_warning && (
              <p className="mt-2.5 text-xs text-amber-300/90 bg-amber-950/40 border border-amber-800/40 rounded p-2">
                ⚠️ {weights.consistency_warning}
              </p>
            )}
          </div>

          {/* Pairwise Questions */}
          <div className="space-y-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Which matters more? Compare two at a time<InfoTip title={GLOSSARY.ahp.title}>{GLOSSARY.ahp.body}</InfoTip>
            </h3>

            {PAIRWISE_CONFIG.map(({ key, labelA, labelB, description }) => {
              const currentVal = matrix[key];
              return (
                <div
                  key={key}
                  className="rounded-xl bg-slate-800/40 border border-slate-800 p-3.5 space-y-2 hover:border-slate-700 transition"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-white">{labelA}</span>
                    <span className="text-slate-400">vs</span>
                    <span className="font-semibold text-white">{labelB}</span>
                  </div>
                  <p className="text-xs text-slate-400">{description}</p>

                  <div className="flex items-center gap-3 pt-1">
                    <span className="text-xs text-indigo-400 font-mono w-16 text-right">
                      {currentVal < 1 ? `1/${Math.round(1 / currentVal)}x` : `${currentVal.toFixed(1)}x`}
                    </span>
                    <input
                      type="range"
                      aria-label={`How much more important is ${labelA} than ${labelB}`}
                      aria-valuetext={currentVal < 1 ? `${labelB} is ${Math.round(1 / currentVal)} times more important` : currentVal === 1 ? 'Equally important' : `${labelA} is ${currentVal.toFixed(1)} times more important`}
                      min="0.2"
                      max="5.0"
                      step="0.1"
                      value={currentVal}
                      onChange={(e) => handleSliderChange(key, parseFloat(e.target.value))}
                      className="flex-1 h-1.5 bg-slate-700 rounded-lg appearance-none cursor-pointer accent-indigo-500"
                    />
                    <div className="flex justify-between text-xs text-slate-400 w-28">
                      <span>{labelB}</span>
                      <span>Equal</span>
                      <span>{labelA}</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Footer Actions */}
        <div className="border-t border-slate-800 pt-4 flex items-center justify-between">
          <span role={isError ? 'alert' : 'status'} className={`text-sm font-medium ${isError ? 'text-rose-300' : 'text-emerald-300'}`}>{statusMsg}</span>
          <div className="flex items-center gap-3">
            <button
              onClick={onClose}
              className="rounded-lg px-4 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800 transition"
            >
              Cancel
            </button>
            <button
              onClick={handleApply}
              disabled={applying || loading}
              className="rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-5 py-2 text-xs font-bold text-white shadow-lg shadow-indigo-600/30 transition flex items-center gap-1.5"
            >
              {applying ? 'Re-ranking…' : 'Apply and re-rank'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
