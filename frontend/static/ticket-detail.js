(() => {
    document.querySelectorAll("[data-ticket-comment-dialog]").forEach((dialog) => {
        const openButton = document.getElementById(dialog.dataset.trigger);
        const cancelButton = dialog.querySelector("[data-dialog-cancel]");
        const form = dialog.querySelector("form");
        const comment = dialog.querySelector("textarea");
        const error = dialog.querySelector("[data-dialog-error]");

        if (!openButton || !cancelButton || !form || !comment || !error) {
            return;
        }
        const descriptionIds = (comment.getAttribute("aria-describedby") || "")
            .split(/\s+/).filter((id) => id && id !== error.id);

        function openDialog() {
            if (!dialog.open) {
                dialog.showModal();
                document.documentElement.classList.add("ticket-dialog-open");
            }
            comment.focus();
        }

        function clearError() {
            error.hidden = true;
            comment.removeAttribute("aria-invalid");
            comment.setAttribute("aria-describedby", descriptionIds.join(" "));
        }

        openButton.addEventListener("click", openDialog);
        cancelButton.addEventListener("click", () => dialog.close());

        dialog.addEventListener("close", () => {
            document.documentElement.classList.remove("ticket-dialog-open");
            openButton.focus();
        });

        form.addEventListener("submit", (event) => {
            if (!comment.value.trim()) {
                event.preventDefault();
                error.hidden = false;
                comment.setAttribute("aria-invalid", "true");
                comment.setAttribute("aria-describedby", [...descriptionIds, error.id].join(" "));
                comment.focus();
                return;
            }
            comment.value = comment.value.trim();
            clearError();
        });

        comment.addEventListener("input", () => {
            if (comment.value.trim()) {
                clearError();
            }
        });

        if (dialog.dataset.openOnLoad === "true") {
            openDialog();
        }
    });
})();
