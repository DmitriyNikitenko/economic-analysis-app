import { useEffect, useState } from "react";
import type { Domain, LayerConfig } from "../layers";

type DomainConfig = LayerConfig["domains"][number];

// Настройка радиуса досягаемости для одного экономического домена
// Ползунок и текстовое поле синхронизированы
export default function RadiusControl({
  domain,
  onChange,
}: {
  domain: DomainConfig;
  onChange: (domain: Domain, radiusKm: number) => void;
}) {
  // Максимальный радиус, установленный backend
  // Он не меняется при перемещении ползунка
  const maxRadius = Math.max(
    0,
    domain.max_radius_km ?? domain.radius_km
  );

  // Храним временное значение текущего радиуса в текстовом поле, чтобы пользователь мог вводить число вручную
  const [draft, setDraft] = useState(String(domain.radius_km)); 

  // Если радиус изменился ползунком или внешней настройкой, обновляем текстовое поле
  useEffect(() => {
    setDraft(String(domain.radius_km));
  }, [domain.radius_km]);

  // Проверяем введённое значение, нормализуем его и вызываем onChange, если оно корректно.
  // Ограничиваем его диапазоном от 0 до maxRadius
  function commitDraft() {
    const normalized = draft.trim().replace(",", ".");
    const parsed = Number(normalized);

    if (!normalized || !Number.isFinite(parsed)) {
      setDraft(String(domain.radius_km));
      return;
    }

    // Округляем до шага 0.5 км и ограничиваем максимумом домена.
    const rounded = Math.round(parsed * 2) / 2;
    const radius = Math.min(maxRadius, Math.max(0, rounded));

    setDraft(String(radius));
    onChange(domain.id, radius);
  }

  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="mb-2 flex items-center justify-between gap-3">
        <label htmlFor={`radius-${domain.id}`} className="font-medium">
          {domain.label}
        </label>
        <div className="flex items-center gap-2">
          {/* Текстовое поле для ввода радиуса в километрах */}
          <input
            id={`radius-${domain.id}`}
            type="text"
            inputMode="decimal"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onBlur={commitDraft}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                commitDraft();
                event.currentTarget.blur();
              }

              if (event.key === "Escape") {
                setDraft(String(domain.radius_km));
                event.currentTarget.blur();
              }
            }}
            aria-label={`Радиус связей: ${domain.label}, километры`}
            className="w-20 rounded-md border border-slate-300 px-2 py-1.5 text-right tabular-nums"
          />

          <span className="text-sm text-slate-500">км</span>
        </div>
      </div>

      {/* Текстовое поле и ползунок синхронизированы: изменение одного обновляет другое. */}
      {/* Ползунок использует индивидуальный максимум домена. */}
      <input
        type="range"
        min={0}
        max={maxRadius}
        step={0.5}
        value={Math.min(domain.radius_km, maxRadius)}
        onChange={(event) => {
          const radius = Number(event.target.value);
          setDraft(String(radius));
          onChange(domain.id, radius);
        }}
        aria-label={`Ползунок радиуса: ${domain.label}`}
        className="w-full cursor-pointer accent-sky-700"
      />

      {/* Показываем фактический диапазон ползунка. */}
      <div className="mt-1 flex justify-between text-xs text-slate-500">
        <span>0 км</span>
        <span>{maxRadius} км</span>
      </div>
    </div>
  );
}