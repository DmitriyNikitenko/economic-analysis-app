import type { TopPlace } from "../../layers";
import { KIND_LABELS } from "../../utils/mapStyles";

// Описываем параметры, которые родительский компонент MapView
// передаёт панели TopPlacesPanel.
type Props = {
    places: TopPlace[];  // places — массив объектов рейтинга.
    scopeLabel: string;  // scopeLabel — название территории: регион или выбранный район.
    domainLabel: string;  // domainLabel — название активного экономического домена.
    hasStats: boolean;  // hasStats — наличие статистики для выбранной территории и домена.
    selectedPlaceId: string | null;  // selectedPlaceId — ID объекта, выбранного пользователем.
    availablePlaceIds: ReadonlySet<string>;  // availablePlaceIds — множество ID объектов, для которых найдены координаты.
    isDistrictSelected: boolean;  // isDistrictSelected — показывает, выбран ли конкретный район.
    onClearDistrict: () => void;  // onClearDistrict — функция сброса выбора района.
    onSelectPlace: (id: string) => void;  // onSelectPlace — функция обработки выбора объекта из рейтинга.
};

// Создаём компонент панели рейтинга популярных мест притяжения.
//
// Получает данные и функции от родительского компонента MapView.
// Самостоятельно данные из metrics.json не загружает,
// а только отображает переданный список объектов.
export default function TopPlacesPanel({
    places,
    scopeLabel,
    domainLabel,
    hasStats,
    selectedPlaceId,
    availablePlaceIds,
    isDistrictSelected,
    onClearDistrict,
    onSelectPlace,
}: Props) {
    // Возвращаем JSX-разметку панели.
    // Внутри неё отображаются заголовок, информация о территории,
    // кнопка возврата к региону и список популярных объектов.
    return (
        // Основной контейнер панели рейтинга.
        // Располагается под картой и содержит список наиболее популярных объектов.
        <section className="border-t border-slate-200 bg-white p-4">
            {/* Верхняя часть панели с названием рейтинга,
                информацией о выбранной территории и экономическом домене,
                а также кнопкой сброса фильтра района. */}
            <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
                <div>
                    {/* Заголовок панели.*/}
                    <h3 className="text-lg font-semibold text-slate-800">
                        Топ мест притяжения
                    </h3>

                    {/* Информация о выбранной территории и экономическом домене. */}
                    <p className="mt-1 text-sm text-slate-500">
                        {scopeLabel} · {domainLabel}
                    </p>

                    <p className="mt-1 text-xs text-slate-400">
                        Нажмите на объект, чтобы выделить его на карте.
                    </p>
                </div>

                {/* Кнопка отображается только тогда, когда выбран конкретный район.
                    При нажатии вызывается onClearDistrict, которая сбрасывает
                    фильтр района и возвращает региональный рейтинг. */}
                {/* && означает, что кнопка будет отображаться только тогда, когда isDistrictSelected истинно.*/}
                {isDistrictSelected && (
                    <button
                        type="button"
                        onClick={onClearDistrict}
                        className="rounded-lg border border-slate-300 px-3 py-2 text-sm hover:bg-slate-50"
                    >
                        Весь регион
                    </button>
                )}
            </div>

            {/* Проверяем состояние данных и определяем,
                что именно нужно показать пользователю:
            
                1. Если статистика отсутствует — показываем сообщение.
                2. Если статистика есть, но список пуст — сообщаем,
                что объектов в рейтинге пока нет.
                3. Если объекты найдены — отображаем рейтинг. */}
            {!hasStats ? (
                <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">
                    Статистика для выбранного домена не сформирована.
                </p>
            ) : places.length === 0 ? (
                <p className="rounded-lg bg-slate-50 p-4 text-sm text-slate-500">
                    Для выбранной территории пока нет объектов в топе.
                </p>
            ) : (
                // Создаём нумерованный список объектов рейтинга.
                // Grid размещает карточки в несколько столбцов:
                // один столбец на небольших экранах,
                // два на средних и три на больших экранах.
                <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {/* Перебираем все объекты рейтинга.
                        Для каждого объекта формируем отдельную карточку.
                        index используется для отображения позиции объекта в рейтинге. */}
                    {places.map((place, index) => {
                        // Получаем читаемое название типа объекта из словаря KIND_LABELS.
                        // Если оно отсутствует, используем исходное значение kind.
                        const kindLabel = KIND_LABELS[place.kind] ?? place.kind;

                        // Получаем название и адрес объекта.
                        // trim() удаляет лишние пробелы в начале и конце строки.
                        // Если значение отсутствует, вместо него используем пустую строку,
                        // чтобы избежать отображения null или undefined.
                        const address = place.address?.trim() || "";
                        const name = place.name?.trim() || "";

                        // Формируем заголовок карточки.
                        //
                        // Если у объекта есть название — используем его.
                        // Если название отсутствует — объединяем тип объекта и адрес.
                        // Если нет ни названия, ни адреса — показываем
                        // стандартную надпись «Объект без названия».
                        const title = name
                            ? name
                            : [kindLabel, address]
                                .filter(Boolean)
                                .join(" · ") || "Объект без названия";

                        // Проверяем, существует ли ID объекта в множестве availablePlaceIds.
                        // Если ID присутствует, значит, координаты объекта найдены
                        // в subjects.geojson и его можно показать на карте.
                        const canLocate = availablePlaceIds.has(place.id);

                        // Проверяем, совпадает ли ID текущего объекта
                        // с ID объекта, выбранного пользователем.
                        // Используется для визуального выделения карточки.
                        const isSelected = selectedPlaceId === place.id;

                        return (
                            // Создаём отдельный элемент нумерованного списка.
                            // В качестве key используем уникальный ID объекта.
                            <li key={place.id}>
                                {/* Карточка объекта сделана интерактивной кнопкой.
                                
                                    Если координаты найдены, кнопка доступна.
                                    При нажатии вызывается onSelectPlace с ID объекта.
                                    Если координат нет, переход на карту невозможен
                                    и кнопка становится неактивной. */}
                                <button
                                    type="button"
                                    disabled={!canLocate}
                                    aria-pressed={isSelected}  // выбрана ли данная кнопка в данный момент
                                    onClick={() => onSelectPlace(place.id)}
                                    
                                    // Если координаты объекта отсутствуют,
                                    // при наведении показываем причину недоступности кнопки.
                                    title={
                                        !canLocate
                                            ? "Нет координат объекта в subjects.geojson"
                                            : undefined
                                    }

                                    // Формируем CSS-классы карточки в зависимости от её состояния.
                                    //
                                    // Если объект выбран:
                                    // добавляем синюю рамку, светлый фон и внешнее выделение.
                                    //
                                    // Если объект не выбран:
                                    // используем обычную серую рамку и эффект при наведении.
                                    //
                                    // Если координат нет:
                                    // отключаем курсор выбора и уменьшаем прозрачность карточки.
                                    className={`flex h-full w-full items-start gap-3 rounded-xl border p-3 text-left transition ${isSelected
                                            ? "border-sky-500 bg-sky-50 ring-2 ring-sky-200"
                                            : "border-slate-200 hover:border-sky-300 hover:bg-slate-50"
                                        } ${!canLocate
                                            ? "cursor-not-allowed opacity-50"
                                            : "cursor-pointer"
                                        }`}
                                >
                                    {/* Позиция объекта в рейтинге */}
                                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-100 text-sm font-semibold text-slate-700">
                                        {index + 1}
                                    </span>

                                    <span className="min-w-0 flex-1">
                                        {/* Выводим сформированное название объекта.
                                            Если оригинальное название отсутствует,
                                            показываем тип объекта и адрес. */}
                                        <span className="block break-words font-semibold text-slate-800">
                                            {title}
                                        </span>

                                        {/* Тип и группа */}
                                        <span className="mt-1 block text-xs text-slate-500">
                                            {kindLabel}
                                            {place.group ? ` · ${place.group}` : ""}
                                        </span>

                                        {/* Отображаем адрес только в том случае,
                                            если у объекта есть и название, и адрес.
                                            Если название отсутствует, адрес уже включён в title. */}
                                        {name && address && (
                                            <span className="mt-1 block text-xs text-slate-500">
                                                {address}
                                            </span>
                                        )}

                                        {/* Показываем количественные показатели популярности объекта.
                                            edge_count — количество связей объекта в экономическом графе.
                                            score — итоговая оценка популярности, рассчитанная backend. */}
                                        <span className="mt-2 flex flex-wrap gap-3 text-xs text-slate-600">
                                            <span>
                                                Связей: <strong>{place.edge_count}</strong>
                                            </span>

                                            <span>
                                                Оценка:{" "}
                                                <strong>
                                                    {/* Проверяем, является ли score конечным числом.
                                                        Если значение корректное, отображаем его с двумя знаками после запятой.
                                                        Если значение некорректное, вместо него показываем прочерк. */}
                                                    {Number.isFinite(place.score)
                                                        ? place.score.toFixed(2)
                                                        : "—"}
                                                </strong>
                                            </span>
                                        </span>

                                        {/* Если объект отсутствует в subjects.geojson
                                            и его координаты не удалось найти,
                                            показываем пользователю предупреждение.
                                            Такая карточка остаётся в рейтинге, но выбрать её нельзя. */}
                                        {!canLocate && (
                                            <span className="mt-2 block text-xs text-amber-700">
                                                Нет координат для перехода на карте
                                            </span>
                                        )}
                                    </span>
                                </button>
                            </li>
                        );
                    })}
                </ol>
            )}
        </section>
    );
}
