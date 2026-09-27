"""Loopback API for explicit definition review and project-scoped runtime state."""
from backend.core.config import PROJECT
from backend.core.routing import Route
from .service import Service


def routes(context):
    service = Service(context.jobs.repository.database, PROJECT)
    context.public_services['step_tracker'] = service

    def action(body, params):
        op = body.get('action')
        repo = service.repository
        if op == 'projects':
            return {'projects': repo.projects()}
        if op == 'project':
            row = repo.project(body.get('project_id'))
            if not row:
                raise ValueError('Project not found')
            return row
        if op == 'steps':
            if not repo.project(body.get('project_id')):
                raise ValueError('Project not found')
            return {'steps': repo.steps(body['project_id'], body.get('status'))}
        if op == 'step':
            row = repo.step(body.get('project_id'), body.get('step_id'))
            if not row:
                raise ValueError('Step not found')
            return row
        if op == 'bootstrap_preview':
            return service.bootstrap.preview_new(body.get('fields', {}))
        if op == 'bootstrap_apply':
            return service.bootstrap.apply_new(body.get('fields', {}), body.get('fingerprint'))
        if op == 'agents_status':
            return service.bootstrap.agents_status(body.get('project_id'))
        if op == 'agents_preview':
            return service.bootstrap.preview_agents(body.get('project_id'))
        if op == 'agents_apply':
            return service.bootstrap.apply_agents(body.get('project_id'), body.get('fingerprint'), body.get('approved'))
        if op == 'remote_preview':
            return service.bootstrap.preview_remote(body.get('project_id'), body.get('name'), body.get('url'))
        if op == 'remote_apply':
            return service.bootstrap.apply_remote(body.get('project_id'), body.get('name'), body.get('url'),
                                                  body.get('fingerprint'), body.get('approved'))
        if op == 'import_preview':
            return service.import_preview(body.get('kind'), body.get('text'), body.get('filename'))
        if op == 'import_apply':
            return service.import_apply(body.get('kind'), body.get('text'), body.get('filename'), body.get('fingerprint'))
        if op == 'sync_preview':
            return {'entries': service.sync_preview()}
        if op == 'sync_apply':
            return {'entries': service.sync_apply(body.get('approvals'))}
        if op == 'status':
            return repo.status(body.get('project_id'), body.get('step_id'), body.get('target'),
                               result=body.get('result'), result_commit=body.get('result_commit'))
        if op == 'accept_next':
            if body.get('owner_accepted') is not True:
                raise ValueError('Explicit owner acceptance required')
            return repo.accept_and_start(body.get('project_id'), body.get('previous_id'), body.get('current_id'))
        if op == 'snapshot':
            return service.snapshot(body.get('project_id'), body.get('step_id'))
        raise ValueError('Unknown Step Tracker action')

    return [Route('POST', '/api/step_tracker', action, 300_000)]
