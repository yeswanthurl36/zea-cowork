"""Test workspace persistence and isolation against an independent in-memory database."""

import asyncio
import unittest
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from open_webui.internal.db import get_async_session
from open_webui.models.cowork import CoworkArtifact, CoworkReport, CoworkTask
from open_webui.models.users import User
from open_webui.routers.cowork import router
from open_webui.utils.auth import get_verified_user


class ProductivityAPITests(unittest.TestCase):
    def setUp(self):
        self.engine = create_async_engine('sqlite+aiosqlite:///:memory:', poolclass=StaticPool)
        factory = async_sessionmaker(self.engine, expire_on_commit=False)
        self.identity = SimpleNamespace(id='employee-1', name='Employee 1', role='user', timezone='Asia/Kolkata')

        async def initialize():
            async with self.engine.begin() as conn:
                for model in (User, CoworkTask, CoworkReport, CoworkArtifact):
                    await conn.run_sync(model.__table__.create)
            async with factory() as db:
                db.add_all(
                    [
                        User(id='employee-1', name='Employee 1', email='one@example.invalid', role='user'),
                        User(id='employee-2', name='Employee 2', email='two@example.invalid', role='user'),
                        User(id='admin', name='Admin', email='admin@example.invalid', role='admin'),
                    ]
                )
                await db.commit()

        asyncio.run(initialize())

        async def session():
            async with factory() as db:
                yield db

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_async_session] = session
        app.dependency_overrides[get_verified_user] = lambda: self.identity
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        asyncio.run(self.engine.dispose())

    def login_as(self, identity, role='user'):
        self.identity = SimpleNamespace(id=identity, name=identity, role=role, timezone='Asia/Kolkata')

    def test_task_assignment_and_report_visibility(self):
        response = self.client.post('/tasks', json={'title': 'Prepare report', 'status': 'todo'})
        self.assertEqual(response.status_code, 201)
        task = response.json()
        self.assertEqual(
            self.client.post('/tasks', json={'title': 'Other task', 'assignee_id': 'employee-2'}).status_code, 403
        )
        self.login_as('employee-2')
        self.assertEqual(self.client.get('/tasks').json(), [])
        self.assertEqual(self.client.put(f'/tasks/{task["id"]}', json={'title': 'Change'}).status_code, 404)
        self.login_as('admin', 'admin')
        assigned = self.client.post('/tasks', json={'title': 'Assigned task', 'assignee_id': 'employee-2'}).json()
        self.login_as('employee-2')
        self.assertEqual(self.client.get('/tasks').json()[0]['id'], assigned['id'])
        done = self.client.put(f'/tasks/{assigned["id"]}', json={'title': 'Assigned task', 'status': 'done'}).json()
        self.assertIsNotNone(done['completed_at'])
        self.assertEqual(self.client.delete(f'/tasks/{assigned["id"]}').status_code, 403)
        self.assertEqual(
            self.client.put('/reports', json={'report_date': '2026-12-03', 'completed': 'Done'}).status_code, 200
        )
        self.login_as('admin', 'admin')
        self.assertEqual(self.client.get('/reports').json(), [])
        self.login_as('employee-2')
        self.assertEqual(
            self.client.put(
                '/reports', json={'report_date': '2026-12-03', 'completed': 'Done', 'status': 'submitted'}
            ).status_code,
            200,
        )
        self.login_as('admin', 'admin')
        self.assertEqual(self.client.get('/reports').json()[0]['status'], 'submitted')

    def test_private_artifact_library(self):
        file = self.client.post(
            '/artifacts', json={'title': 'Test workbook', 'format': 'xlsx', 'content': 'A,B\n1,2'}
        ).json()
        self.assertEqual(self.client.get('/artifacts').json()[0]['filename'], 'Test-workbook.xlsx')
        self.assertEqual(self.client.get(f'/artifacts/{file["id"]}/download').status_code, 200)
        self.login_as('employee-2')
        self.assertEqual(self.client.get('/artifacts').json(), [])
        self.assertEqual(self.client.get(f'/artifacts/{file["id"]}/download').status_code, 404)
        self.login_as('employee-1')
        self.assertEqual(self.client.delete(f'/artifacts/{file["id"]}').status_code, 204)


if __name__ == '__main__':
    unittest.main()
