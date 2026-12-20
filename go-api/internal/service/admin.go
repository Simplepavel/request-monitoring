package service

import (
	"context"
	"errors"
	"fmt"
	"github.com/Simplepavel/request-monitoring/go-api/internal/repository"
	"strings"
	"unicode/utf8"
)

var (
	ErrForbidden                  = errors.New("недостаточно прав")
	ErrCannotDeactivateExecutor   = errors.New("исполнителя нельзя деактивировать")
	ErrCannotActivateExecutor     = errors.New("исполнителя нельзя активировать")
	ErrInvalidUserSearch          = errors.New("неверный поиск пользователя")
	ErrCannotAssignExecutor       = errors.New("Учетная запись пользователя отключена или удалена.")
	ErrExecutorInAnotherDormitory = errors.New("Пользователь уже работает исполнителем в другом общежитии.")
	ErrExecutorOpenTickets        = errors.New("У исполнителя есть незавершенные заявки. Дождитесь их закрытия.")
	ErrExecutorProfileChanged     = errors.New("Исполнитель больше не закреплен за вашим общежитием. Обновите список.")
	ErrInvalidTicketPriority      = errors.New("приоритет заявки вне диапазона")
	ErrCannotManageTicket         = errors.New("заявку нельзя изменить")
	ErrCannotDeactivateAdmin      = errors.New("администратора нельзя отключить")
)

type AdminService struct {
	repo *repository.Repository
}

func NewAdminService(repo *repository.Repository) *AdminService {
	return &AdminService{
		repo: repo,
	}
}

func (service *AdminService) AssignExecutor( //назначить исполнителя
	ctx context.Context,
	managerID int64,
	assignment repository.ExecutorAssignment,
) error {
	canManage, err := service.repo.CanManageDormitory(
		ctx,
		managerID,
		assignment.DormitoryID,
	)
	if err != nil {
		return fmt.Errorf("проверить права администратора: %w", err)
	}

	if !canManage {
		return ErrForbidden
	}

	err = service.repo.AssignExecutor(ctx, assignment)
	switch {
	case errors.Is(err, repository.ErrExecutorInAnotherDormitory):
		return ErrExecutorInAnotherDormitory
	case errors.Is(err, repository.ErrExecutorOpenTickets):
		return ErrExecutorOpenTickets
	case errors.Is(err, repository.ErrExecutorProfileChanged):
		return ErrExecutorProfileChanged
	case errors.Is(err, repository.ErrExecutorUnavailable):
		return ErrCannotAssignExecutor
	case err != nil:
		return fmt.Errorf("назначить исполнителя: %w", err)
	}

	return nil
}

func (service *AdminService) requireSuperAdmin(ctx context.Context, managerID int64) error {
	isSuperAdmin, err := service.repo.IsActiveSuperAdmin(ctx, managerID)
	if err != nil {
		return fmt.Errorf("проверить права супер-администратора: %w", err)
	}
	if !isSuperAdmin {
		return ErrForbidden
	}
	return nil
}

func (service *AdminService) ListAdmins(
	ctx context.Context,
	managerID int64,
	dormitoryID *int64,
) ([]repository.AdminListItem, error) {
	if err := service.requireSuperAdmin(ctx, managerID); err != nil {
		return nil, err
	}
	return service.repo.ListAdmins(ctx, dormitoryID)
}

func (service *AdminService) AdminHistory(
	ctx context.Context,
	managerID int64,
	dormitoryID *int64,
) ([]repository.AdminHistoryEvent, error) {
	if err := service.requireSuperAdmin(ctx, managerID); err != nil {
		return nil, err
	}
	return service.repo.AdminHistory(ctx, dormitoryID)
}

func (service *AdminService) AssignAdmin( // назначить админа
	ctx context.Context,
	managerID int64,
	assignment repository.AdminAssignment,
) error {
	if err := service.requireSuperAdmin(ctx, managerID); err != nil {
		return err
	}

	if err := service.repo.AssignAdmin(ctx, managerID, assignment); err != nil {
		return fmt.Errorf("назначить администратора: %w", err)
	}

	return nil
}

func (service *AdminService) DeactivateAdmin(ctx context.Context, managerID, userID int64) error {
	if managerID <= 0 || userID <= 0 {
		return ErrCannotDeactivateAdmin
	}
	if err := service.requireSuperAdmin(ctx, managerID); err != nil {
		return err
	}
	err := service.repo.DeactivateAdmin(ctx, managerID, userID)
	if errors.Is(err, repository.ErrAdminUnavailable) {
		return ErrCannotDeactivateAdmin
	}
	if err != nil {
		return fmt.Errorf("снять роль администратора: %w", err)
	}
	return nil
}

func (service *AdminService) DeactivateExecutor(
	ctx context.Context,
	managerID int64,
	deactivation repository.ExecutorDeactivation,
) error {
	canManage, err := service.repo.CanManageDormitory(
		ctx,
		managerID,
		deactivation.DormitoryID,
	)
	if err != nil {
		return fmt.Errorf("проверить права администратора: %w", err)
	}

	if !canManage {
		return ErrForbidden
	}

	err = service.repo.DeactivateExecutor(ctx, deactivation)
	if errors.Is(err, repository.ErrExecutorUnavailable) {
		return ErrCannotDeactivateExecutor
	}
	if err != nil {
		return fmt.Errorf("деактивировать исполнителя: %w", err)
	}

	return nil
}

func (service *AdminService) ActivateExecutor(
	ctx context.Context,
	managerID int64,
	activation repository.ExecutorActivation,
) error {
	canManage, err := service.repo.CanManageDormitory(
		ctx,
		managerID,
		activation.DormitoryID,
	)
	if err != nil {
		return fmt.Errorf("проверить права на активацию исполнителя: %w", err)
	}

	if !canManage {
		return ErrForbidden
	}

	err = service.repo.ActivateExecutor(ctx, activation)
	if errors.Is(err, repository.ErrExecutorUnavailable) {
		return ErrCannotActivateExecutor
	}
	if err != nil {
		return fmt.Errorf("активировать исполнителя: %w", err)
	}

	return nil
}

func (service *AdminService) adminDormitory(ctx context.Context, managerID int64) (int64, error) {
	if managerID <= 0 {
		return 0, ErrForbidden
	}
	dormitoryID, isAdmin, err := service.repo.GetActiveAdminDormitoryID(ctx, managerID)
	if err != nil {
		return 0, fmt.Errorf("получить общежитие администратора: %w", err)
	}
	if !isAdmin {
		return 0, ErrForbidden
	}
	return dormitoryID, nil
}

func (service *AdminService) ListExecutors(
	ctx context.Context,
	managerID int64,
) ([]repository.ExecutorListItem, error) {
	dormitoryID, err := service.adminDormitory(ctx, managerID)
	if err != nil {
		return nil, err
	}
	return service.repo.ListExecutors(ctx, dormitoryID)
}

func (service *AdminService) ListTickets(
	ctx context.Context,
	managerID int64,
) ([]repository.AdminTicket, error) {
	dormitoryID, err := service.adminDormitory(ctx, managerID)
	if err != nil {
		return nil, err
	}
	return service.repo.GetAdminTickets(ctx, dormitoryID)
}

func (service *AdminService) SearchUsers(
	ctx context.Context,
	managerID int64,
	query string,
) ([]repository.SearchUserResult, error) {
	if managerID <= 0 {
		return nil, ErrForbidden
	}

	query = strings.TrimSpace(query)
	queryLength := utf8.RuneCountInString(query)
	if queryLength < 2 || queryLength > 100 {
		return nil, ErrInvalidUserSearch
	}

	isSuperAdmin, err := service.repo.IsActiveSuperAdmin(ctx, managerID)
	if err != nil {
		return nil, fmt.Errorf("проверить права супер-администратора: %w", err)
	}

	if !isSuperAdmin {
		_, isAdmin, err := service.repo.GetActiveAdminDormitoryID(ctx, managerID)
		if err != nil {
			return nil, fmt.Errorf("проверить права администратора: %w", err)
		}
		if !isAdmin {
			return nil, ErrForbidden
		}
	}

	users, err := service.repo.SearchUsers(ctx, query, isSuperAdmin)
	if err != nil {
		return nil, fmt.Errorf("найти пользователей: %w", err)
	}

	return users, nil
}

func (service *AdminService) SetTicketPriority(ctx context.Context, managerID, ticketID int64, priority int) error {
	if managerID <= 0 || ticketID <= 0 {
		return ErrCannotManageTicket
	}
	if priority < 1 || priority > 4 {
		return ErrInvalidTicketPriority
	}
	allowed, err := service.repo.CanManageTicket(ctx, managerID, ticketID)
	if err != nil {
		return fmt.Errorf("проверить права на изменение приоритета: %w", err)
	}
	if !allowed {
		return ErrForbidden
	}
	err = service.repo.SetTicketPriority(ctx, managerID, ticketID, priority)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotManageTicket
	}
	if err != nil {
		return fmt.Errorf("изменить приоритет заявки: %w", err)
	}
	return nil
}

func (service *AdminService) ReassignTicket(ctx context.Context, managerID, ticketID, executorID int64) error {
	if managerID <= 0 || ticketID <= 0 || executorID <= 0 {
		return ErrCannotManageTicket
	}
	allowed, err := service.repo.CanManageTicket(ctx, managerID, ticketID)
	if err != nil {
		return fmt.Errorf("проверить права на переназначение: %w", err)
	}
	if !allowed {
		return ErrForbidden
	}
	err = service.repo.ReassignTicket(ctx, ticketID, executorID, managerID)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotManageTicket
	}
	if err != nil {
		return fmt.Errorf("переназначить заявку: %w", err)
	}
	return nil
}
