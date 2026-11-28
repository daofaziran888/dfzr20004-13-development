"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import resource, pipeline_routes, release_board_routes

# release_board_routes 的路径为 /api/release-board/* 固定前缀，
# 必须排在通配 /api/{module} 资源路由之前，避免被动态路径抢先匹配。
ROUTERS = [release_board_routes, resource, pipeline_routes]
