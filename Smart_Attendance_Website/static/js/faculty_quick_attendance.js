"use strict";

document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-quick-attendance]").forEach(form => {
        const filters = Array.from(
            form.querySelectorAll("[data-quick-filter]")
        );
        const classroomSelect = form.querySelector(
            "[data-quick-classroom]"
        );
        const status = form.querySelector(
            "[data-quick-attendance-status]"
        );
        const startButton = form.querySelector("[data-quick-start]");

        if (!classroomSelect || !status || !startButton) return;

        const classroomOptions = Array.from(classroomSelect.options)
            .filter(option => option.value)
            .map(option => option.cloneNode(true));

        function updateStatus(visibleCount) {
            const selectedClass = classroomSelect.selectedOptions[0];

            if (selectedClass && selectedClass.value) {
                const studentCount = Number(
                    selectedClass.dataset.students || 0
                );
                const studentLabel = studentCount === 1
                    ? "approved student"
                    : "approved students";

                status.textContent =
                    `${visibleCount} matching class(es). ` +
                    `${studentCount} ${studentLabel} in the selected class.`;
            } else if (visibleCount) {
                status.textContent =
                    `${visibleCount} matching class(es). Select a class to see its approved student count.`;
            } else {
                status.textContent = "No matching classes";
            }

            startButton.disabled = (
                !visibleCount
                || !classroomSelect.value
                || filters.some(filter => !filter.value)
            );
        }

        function getMatchingClassrooms() {
            const selectedFilters = filters.map(filter => ({
                name: filter.dataset.quickFilter,
                value: filter.value.trim().toLowerCase(),
            }));

            return classroomOptions.filter(option =>
                selectedFilters.every(filter =>
                    !filter.value
                    || option.dataset[filter.name] === filter.value
                )
            );
        }

        function renderClassrooms(selectedClassId = "") {
            const matchingClassrooms = getMatchingClassrooms();
            classroomSelect.replaceChildren();

            if (!matchingClassrooms.length) {
                const noMatchOption = document.createElement("option");
                noMatchOption.value = "";
                noMatchOption.textContent = "No matching classes";
                noMatchOption.selected = true;
                noMatchOption.disabled = true;
                classroomSelect.append(noMatchOption);
                classroomSelect.disabled = true;
                updateStatus(0);
                return;
            }

            const placeholder = document.createElement("option");
            placeholder.value = "";
            placeholder.textContent = "Select Subject / Class";
            placeholder.selected = true;
            classroomSelect.append(placeholder);

            matchingClassrooms.forEach(option => {
                classroomSelect.append(option.cloneNode(true));
            });
            classroomSelect.disabled = false;

            if (
                selectedClassId
                && matchingClassrooms.some(
                    option => option.value === selectedClassId
                )
            ) {
                classroomSelect.value = selectedClassId;
            }

            updateStatus(matchingClassrooms.length);
        }

        function setFiltersFromClass(selectedClass) {
            filters.forEach(filter => {
                const value = selectedClass.dataset[
                    filter.dataset.quickFilter
                ];
                const matchingOption = Array.from(filter.options).find(
                    option => option.value.trim().toLowerCase() === value
                );

                if (matchingOption) {
                    filter.value = matchingOption.value;
                }
            });

            renderClassrooms(selectedClass.value);
        }

        filters.forEach(filter => {
            filter.addEventListener("change", () => renderClassrooms());
        });
        classroomSelect.addEventListener("change", () => {
            const selectedClass = classroomOptions.find(
                option => option.value === classroomSelect.value
            );

            if (selectedClass) {
                setFiltersFromClass(selectedClass);
            } else {
                updateStatus(getMatchingClassrooms().length);
            }
        });

        renderClassrooms();
    });
});
