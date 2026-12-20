package handlers

import (
	"context"
	"encoding/json"
	"errors"
	"log"
	"net/http"
	"strconv"
	"time"

	"github.com/Simplepavel/request-monitoring/go-api/internal/middleware"
	"github.com/Simplepavel/request-monitoring/go-api/internal/repository"
	"github.com/Simplepavel/request-monitoring/go-api/internal/service"
)

type assignExecutorRequest struct {
	UserID       int64 `json:"user_id"`
	DormitoryID  int64 `json:"dormitory_id"`
	PositionID   int64 `json:"position_id"`
	PositionOnly bool  `json:"position_only"`
}

func (h *Handler) AssignExecutor(w http.ResponseWriter, r *http.Request) {
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	decoder.DisallowUnknownFields()

	var req assignExecutorRequest
	if err := decoder.Decode(&req); err != nil {
		writeJSONError(w, http.StatusBadRequest, "Некорректный JSON")
		return
	}

	if req.UserID <= 0 || req.DormitoryID <= 0 || req.PositionID <= 0 {
		writeJSONError(w, http.StatusBadRequest, "Все ID должны быть положительными")
		return
	}

	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	err := h.adminService.AssignExecutor(
		ctx,
		managerID,
		repository.ExecutorAssignment{
			UserID:       req.UserID,
			DormitoryID:  req.DormitoryID,
			PositionID:   req.PositionID,
			PositionOnly: req.PositionOnly,
		},
	)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	switch err {
	case service.ErrCannotAssignExecutor, service.ErrExecutorInAnotherDormitory,
		service.ErrExecutorOpenTickets, service.ErrExecutorProfileChanged:
		writeJSONError(w, http.StatusConflict, err.Error())
		return
	}
	if err != nil {
		log.Printf("ошибка назначения исполнителя: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось назначить исполнителя")
		return
	}

	w.WriteHeader(http.StatusNoContent)
}

func adminDormitoryFilter(r *http.Request) (*int64, bool) {
	values, provided := r.URL.Query()["dormitory_id"]
	if !provided {
		return nil, true
	}
	if len(values) != 1 {
		return nil, false
	}
	id, err := strconv.ParseInt(values[0], 10, 64)
	if err != nil || id <= 0 {
		return nil, false
	}
	return &id, true
}

func (h *Handler) ListAdmins(w http.ResponseWriter, r *http.Request) {
	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}

	dormitoryID, ok := adminDormitoryFilter(r)
	if !ok {
		writeJSONError(w, http.StatusBadRequest, "неверный ID общежития")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	admins, err := h.adminService.ListAdmins(ctx, managerID, dormitoryID)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if err != nil {
		log.Printf("ошибка получения списка администраторов: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось получить список администраторов")
		return
	}

	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(admins); err != nil {
		log.Printf("ошибка отправки списка администраторов: %v", err)
	}
}

func (h *Handler) AdminHistory(w http.ResponseWriter, r *http.Request) {
	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}
	dormitoryID, ok := adminDormitoryFilter(r)
	if !ok {
		writeJSONError(w, http.StatusBadRequest, "неверный ID общежития")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()
	events, err := h.adminService.AdminHistory(ctx, managerID, dormitoryID)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if err != nil {
		log.Printf("ошибка получения истории назначений: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось получить историю назначений")
		return
	}
	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(events); err != nil {
		log.Printf("ошибка отправки истории назначений: %v", err)
	}
}

type assignAdminRequest struct {
	UserID      int64 `json:"user_id"`
	DormitoryID int64 `json:"dormitory_id"`
}

func (h *Handler) AssignAdmin(w http.ResponseWriter, r *http.Request) {
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	decoder.DisallowUnknownFields()

	var req assignAdminRequest
	if err := decoder.Decode(&req); err != nil {
		writeJSONError(w, http.StatusBadRequest, "Некорректный JSON")
		return
	}

	if req.UserID <= 0 || req.DormitoryID <= 0 {
		writeJSONError(w, http.StatusBadRequest, "Все ID должны быть положительными")
		return
	}

	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	err := h.adminService.AssignAdmin(
		ctx,
		managerID,
		repository.AdminAssignment{
			UserID:      req.UserID,
			DormitoryID: req.DormitoryID,
		},
	)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if err != nil {
		log.Printf("ошибка назначения администратора: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось назначить администратора")
		return
	}

	w.WriteHeader(http.StatusNoContent)
}

type deactivateAdminRequest struct {
	UserID int64 `json:"user_id"`
}

func (h *Handler) DeactivateAdmin(w http.ResponseWriter, r *http.Request) {
	var req deactivateAdminRequest
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&req); err != nil || req.UserID <= 0 {
		writeJSONError(w, http.StatusBadRequest, "Некорректный пользователь")
		return
	}
	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()
	err := h.adminService.DeactivateAdmin(ctx, managerID, req.UserID)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if errors.Is(err, service.ErrCannotDeactivateAdmin) {
		writeJSONError(w, http.StatusConflict, "администратор не найден или уже отключён")
		return
	}
	if err != nil {
		log.Printf("ошибка снятия роли администратора: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось снять роль администратора")
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

type deactivateExecutorRequest struct {
	UserID      int64 `json:"user_id"`
	DormitoryID int64 `json:"dormitory_id"`
}

func (h *Handler) DeactivateExecutor(w http.ResponseWriter, r *http.Request) {
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	decoder.DisallowUnknownFields()

	var req deactivateExecutorRequest
	if err := decoder.Decode(&req); err != nil {
		writeJSONError(w, http.StatusBadRequest, "Некорректный JSON")
		return
	}

	if req.UserID <= 0 || req.DormitoryID <= 0 {
		writeJSONError(w, http.StatusBadRequest, "Все ID должны быть положительными")
		return
	}

	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	err := h.adminService.DeactivateExecutor(
		ctx,
		managerID,
		repository.ExecutorDeactivation{
			UserID:      req.UserID,
			DormitoryID: req.DormitoryID,
		},
	)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if errors.Is(err, service.ErrCannotDeactivateExecutor) {
		writeJSONError(w, http.StatusNotFound, "исполнитель не найден или уже деактивирован")
		return
	}
	if err != nil {
		log.Printf("ошибка деактивации исполнителя: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось деактивировать исполнителя")
		return
	}

	w.WriteHeader(http.StatusNoContent)
}

type activateExecutorRequest struct {
	UserID      int64 `json:"user_id"`
	DormitoryID int64 `json:"dormitory_id"`
}

func (h *Handler) ActivateExecutor(w http.ResponseWriter, r *http.Request) {
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	decoder.DisallowUnknownFields()

	var req activateExecutorRequest
	if err := decoder.Decode(&req); err != nil {
		writeJSONError(w, http.StatusBadRequest, "Некорректный JSON")
		return
	}

	if req.UserID <= 0 || req.DormitoryID <= 0 {
		writeJSONError(w, http.StatusBadRequest, "Все ID должны быть положительными")
		return
	}

	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	err := h.adminService.ActivateExecutor(
		ctx,
		managerID,
		repository.ExecutorActivation{
			UserID:      req.UserID,
			DormitoryID: req.DormitoryID,
		},
	)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if errors.Is(err, service.ErrCannotActivateExecutor) {
		writeJSONError(w, http.StatusConflict, "исполнитель не найден в этом общежитии или уже активен")
		return
	}
	if err != nil {
		log.Printf("ошибка активации исполнителя: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось активировать исполнителя")
		return
	}

	w.WriteHeader(http.StatusNoContent)
}

func (h *Handler) ListExecutors(w http.ResponseWriter, r *http.Request) {
	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	executors, err := h.adminService.ListExecutors(ctx, managerID)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if err != nil {
		log.Printf("ошибка получения списка исполнителей: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось получить список исполнителей")
		return
	}

	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(executors); err != nil {
		log.Printf("ошибка отправки списка исполнителей: %v", err)
	}
}

type adminTicketResponse struct {
	ID                  int64     `json:"id"`
	DormitoryNumber     int       `json:"dormitory_number"`
	BlockNumber         int       `json:"block_number"`
	RoomLetter          string    `json:"room_letter"`
	LocationDescription string    `json:"location_description"`
	PositionName        string    `json:"position_name"`
	Title               string    `json:"title"`
	Description         string    `json:"description"`
	StatusName          string    `json:"status"`
	Priority            int       `json:"priority"`
	PriorityState       string    `json:"priority_state"`
	AuthorName          string    `json:"author_name"`
	AuthorEmail         string    `json:"author_email"`
	AuthorPhone         string    `json:"author_phone"`
	AssigneeName        string    `json:"assignee_name"`
	AssigneeEmail       string    `json:"assignee_email"`
	AssigneePhone       string    `json:"assignee_phone"`
	CreatedAt           time.Time `json:"created_at"`
}

func (h *Handler) ListAdminTickets(w http.ResponseWriter, r *http.Request) {
	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "необходим вход в систему")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	tickets, err := h.adminService.ListTickets(ctx, managerID)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if err != nil {
		log.Printf("ошибка получения списка заявок администратора: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось получить список заявок")
		return
	}

	response := make([]adminTicketResponse, 0, len(tickets))
	for _, ticket := range tickets {
		response = append(response, adminTicketResponse{
			ID:                  ticket.ID,
			DormitoryNumber:     ticket.DormitoryNumber,
			BlockNumber:         ticket.BlockNumber,
			RoomLetter:          ticket.RoomLetter,
			LocationDescription: ticket.LocationDescription,
			PositionName:        ticket.PositionName,
			Title:               ticket.Title,
			Description:         ticket.Description,
			StatusName:          ticket.StatusName,
			Priority:            ticket.Priority,
			PriorityState:       ticket.PriorityState,
			AuthorName:          ticket.AuthorName,
			AuthorEmail:         ticket.AuthorEmail,
			AuthorPhone:         ticket.AuthorPhone,
			AssigneeName:        ticket.AssigneeName,
			AssigneeEmail:       ticket.AssigneeEmail,
			AssigneePhone:       ticket.AssigneePhone,
			CreatedAt:           ticket.CreatedAt,
		})
	}

	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(response); err != nil {
		log.Printf("ошибка отправки списка заявок администратора: %v", err)
	}
}

type setTicketPriorityRequest struct {
	Priority int `json:"priority"`
}

func (h *Handler) SetTicketPriority(w http.ResponseWriter, r *http.Request) {
	ticketID, err := strconv.ParseInt(r.PathValue("id"), 10, 64)
	if err != nil || ticketID <= 0 {
		writeJSONError(w, http.StatusBadRequest, "некорректный ID заявки")
		return
	}
	var req setTicketPriorityRequest
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&req); err != nil {
		writeJSONError(w, http.StatusBadRequest, "Некорректный JSON")
		return
	}
	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()
	err = h.adminService.SetTicketPriority(ctx, managerID, ticketID, req.Priority)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if errors.Is(err, service.ErrInvalidTicketPriority) {
		writeJSONError(w, http.StatusBadRequest, "приоритет должен быть от 1 до 4")
		return
	}
	if errors.Is(err, service.ErrCannotManageTicket) {
		writeJSONError(w, http.StatusConflict, "заявку нельзя изменить")
		return
	}
	if err != nil {
		log.Printf("ошибка изменения приоритета заявки: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось изменить приоритет заявки")
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

type reassignTicketRequest struct {
	ExecutorID int64 `json:"executor_id"`
}

func (h *Handler) ReassignTicket(w http.ResponseWriter, r *http.Request) {
	ticketID, err := strconv.ParseInt(r.PathValue("id"), 10, 64)
	if err != nil || ticketID <= 0 {
		writeJSONError(w, http.StatusBadRequest, "некорректный ID заявки")
		return
	}
	var req reassignTicketRequest
	decoder := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(&req); err != nil || req.ExecutorID <= 0 {
		writeJSONError(w, http.StatusBadRequest, "некорректный исполнитель")
		return
	}
	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "Необходим вход в систему")
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()
	err = h.adminService.ReassignTicket(ctx, managerID, ticketID, req.ExecutorID)
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if errors.Is(err, service.ErrCannotManageTicket) {
		writeJSONError(w, http.StatusConflict, "заявку нельзя переназначить этому исполнителю")
		return
	}
	if err != nil {
		log.Printf("ошибка переназначения заявки: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось переназначить заявку")
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

type searchUserResponse struct {
	UserID         int64                 `json:"user_id"`
	LastName       string                `json:"last_name"`
	FirstName      string                `json:"first_name"`
	MiddleName     string                `json:"middle_name"`
	Email          string                `json:"email"`
	Roles          []string              `json:"roles"`
	AdminDormitory *repository.Dormitory `json:"admin_dormitory,omitempty"`
}

func (h *Handler) SearchUsers(w http.ResponseWriter, r *http.Request) {
	managerID, ok := middleware.UserIDFromContext(r.Context())
	if !ok {
		writeJSONError(w, http.StatusUnauthorized, "необходим вход в систему")
		return
	}

	ctx, cancel := context.WithTimeout(r.Context(), 5*time.Second)
	defer cancel()

	users, err := h.adminService.SearchUsers(
		ctx,
		managerID,
		r.URL.Query().Get("q"),
	)
	if errors.Is(err, service.ErrInvalidUserSearch) {
		writeJSONError(w, http.StatusBadRequest, "Введите от 2 до 100 символов для поиска")
		return
	}
	if errors.Is(err, service.ErrForbidden) {
		writeJSONError(w, http.StatusForbidden, "недостаточно прав")
		return
	}
	if err != nil {
		log.Printf("ошибка поиска пользователей: %v", err)
		writeJSONError(w, http.StatusInternalServerError, "не удалось найти пользователей")
		return
	}

	response := make([]searchUserResponse, 0, len(users))
	for _, user := range users {
		response = append(response, searchUserResponse{
			UserID:         user.ID,
			LastName:       user.LastName,
			FirstName:      user.FirstName,
			MiddleName:     user.MiddleName,
			Email:          user.Email,
			Roles:          user.Roles,
			AdminDormitory: user.AdminDormitory,
		})
	}

	w.Header().Set("Content-Type", "application/json")
	if err := json.NewEncoder(w).Encode(response); err != nil {
		log.Printf("ошибка отправки результатов поиска пользователей: %v", err)
	}
}
