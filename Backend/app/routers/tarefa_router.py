from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from typing import List
import uuid
from pathlib import Path

from app import schemas, crud, models, auth
from app.database import get_db

router = APIRouter(tags=["Tarefas"])

UPLOAD_DIR = Path("uploads/tarefa_files")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Endpoint para professor criar uma tarefa para um TCC
@router.post("/tccs/{tcc_id}/tarefas", response_model=schemas.TarefaPublic, status_code=status.HTTP_201_CREATED)
async def create_task_for_tcc(
    tcc_id: int,
    tarefa_in: schemas.TarefaCreate,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")

    tcc = await crud.get_tcc_by_id(db, tcc_id)
    if not tcc or tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="TCC não encontrado ou você não é o orientador.")

    nova_tarefa = await crud.create_tarefa(db=db, tarefa_in=tarefa_in, tcc_id=tcc_id)
    await db.commit()
    await db.refresh(nova_tarefa)

    result = await db.execute(
        select(models.Tarefa)
        .options(
            selectinload(models.Tarefa.arquivos),
            selectinload(models.Tarefa.comentarios)
        )
        .where(models.Tarefa.id == nova_tarefa.id)
    )
    tarefa_completa = result.scalars().first()
    return tarefa_completa

# Endpoint para visualizar as tarefas de um TCC
@router.get("/tccs/{tcc_id}/tarefas", response_model=List[schemas.TarefaPublic])
async def get_tasks_for_tcc(
    tcc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor | models.Estudante = Depends(auth.get_current_active_user)
):
    stmt_tcc = select(models.TCC).where(models.TCC.id == tcc_id)
    result_tcc = await db.execute(stmt_tcc)
    tcc = result_tcc.scalar_one_or_none()
    
    if not tcc:
        raise HTTPException(status_code=404, detail="TCC não encontrado.")

    is_orientador = isinstance(current_user, models.Professor) and tcc.orientador_id == current_user.id
    is_aluno = isinstance(current_user, models.Estudante) and tcc.estudante_id == current_user.id

    if not (is_orientador or is_aluno):
        raise HTTPException(status_code=403, detail="Você não tem permissão para visualizar as tarefas deste TCC.")

    stmt_tarefas = select(models.Tarefa).options(
        selectinload(models.Tarefa.arquivos),
        selectinload(models.Tarefa.comentarios)
    ).where(models.Tarefa.tcc_id == tcc_id).order_by(models.Tarefa.id.desc())

    result_tarefas = await db.execute(stmt_tarefas)
    tarefas = result_tarefas.scalars().all()

    return tarefas

# Endpoint para professor editar uma tarefa
@router.put("/tarefas/{tarefa_id}", response_model=schemas.TarefaPublic)
async def update_task(
    tarefa_id: int,
    tarefa_update: schemas.TarefaUpdate,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    tarefa = await crud.get_tarefa_by_id(db, tarefa_id)
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    if tarefa.tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode editar tarefas dos TCCs que orienta.")

    tarefa_atualizada = await crud.update_tarefa(db=db, tarefa=tarefa, tarefa_update=tarefa_update)
    await db.commit()
    await db.refresh(tarefa_atualizada)

    result = await db.execute(
        select(models.Tarefa)
        .options(
            selectinload(models.Tarefa.arquivos),
            selectinload(models.Tarefa.comentarios)
        )
        .where(models.Tarefa.id == tarefa_atualizada.id)
    )
    tarefa_completa = result.scalars().first()
    return tarefa_completa

# Endpoint para professor OU estudante atualizar o status de uma tarefa
@router.patch("/tarefas/{tarefa_id}/status", response_model=schemas.TarefaPublic)
async def update_task_status(
    tarefa_id: int,
    status_update: schemas.TarefaUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(auth.get_current_active_user)
):
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.tcc),
        selectinload(models.Tarefa.arquivos),
        selectinload(models.Tarefa.comentarios)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    tarefa = result.scalar_one_or_none()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")

    is_professor = isinstance(current_user, models.Professor) and tarefa.tcc.orientador_id == current_user.id
    is_student = isinstance(current_user, models.Estudante) and tarefa.tcc.estudante_id == current_user.id
    if not (is_professor or is_student):
        raise HTTPException(status_code=403, detail="Você não tem permissão para alterar o status desta tarefa.")

    tarefa.status = status_update.status
    await db.commit()
    await db.refresh(tarefa)

    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.arquivos),
        selectinload(models.Tarefa.comentarios)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    return result.scalars().first()

# Endpoint para professor deletar uma tarefa
@router.delete("/tarefas/{tarefa_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    tarefa_id: int,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    tarefa = await crud.get_tarefa_by_id(db, tarefa_id)
    if not tarefa:
        return  # 204 No Content
    if tarefa.tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode deletar tarefas dos TCCs que orienta.")
    await crud.delete_tarefa(db, tarefa=tarefa)
    await db.commit()
    return

# Endpoint de debug para verificar TCC e tarefas
@router.get("/debug/tccs/{tcc_id}", response_model=dict)
async def debug_tcc_info(
    tcc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor | models.Estudante = Depends(auth.get_current_active_user)
):
    stmt_tcc = select(models.TCC).where(models.TCC.id == tcc_id)
    result_tcc = await db.execute(stmt_tcc)
    tcc = result_tcc.scalar_one_or_none()
    
    if not tcc:
        return {
            "tcc_found": False,
            "tcc_id": tcc_id,
            "current_user_type": type(current_user).__name__,
            "current_user_id": current_user.id,
            "message": "TCC não encontrado"
        }
    
    stmt_tarefas = select(models.Tarefa).options(
        selectinload(models.Tarefa.arquivos),
        selectinload(models.Tarefa.comentarios)
    ).where(models.Tarefa.tcc_id == tcc_id)
    
    result_tarefas = await db.execute(stmt_tarefas)
    tarefas = result_tarefas.scalars().all()
    
    is_orientador = isinstance(current_user, models.Professor) and tcc.orientador_id == current_user.id
    is_aluno = isinstance(current_user, models.Estudante) and tcc.estudante_id == current_user.id
    
    return {
        "tcc_found": True,
        "tcc_id": tcc_id,
        "tcc_orientador_id": tcc.orientador_id,
        "tcc_estudante_id": tcc.estudante_id,
        "current_user_type": type(current_user).__name__,
        "current_user_id": current_user.id,
        "is_orientador": is_orientador,
        "is_aluno": is_aluno,
        "has_permission": is_orientador or is_aluno,
        "total_tarefas": len(tarefas),
        "tarefas_titulos": [t.titulo for t in tarefas],
        "tarefas_status": [t.status for t in tarefas]
    }

# Endpoint para adicionar comentários em tarefas
@router.post("/tarefas/{tarefa_id}/comentarios", response_model=schemas.ComentarioPublic)
async def adicionar_comentario_tarefa(
    tarefa_id: int,
    comentario_in: schemas.ComentarioCreate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(auth.get_current_active_user)
):
    usuario_nome = getattr(current_user, "nome", "Usuário")
    tarefa = await crud.get_tarefa_by_id(db, tarefa_id)
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    novo_comentario = await crud.create_comentario(db, comentario_in, usuario_nome, tarefa_id)
    print(f"DEBUG: Comentário criado com id={novo_comentario.id}, texto={novo_comentario.texto}")
    return novo_comentario

@router.get("/comentarios", response_model=List[schemas.ComentarioPublic])
async def get_all_comentarios(
    db: AsyncSession = Depends(get_db),
    current_user=Depends(auth.get_current_active_user)
):
    result = await db.execute(select(models.Comentario))
    comentarios = result.scalars().all()
    return comentarios

@router.get("/comentarios/{comentario_id}", response_model=schemas.ComentarioPublic)
async def get_comentario_by_id_endpoint(
    comentario_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(auth.get_current_active_user)
):
    comentario = await crud.get_comentario_by_id(db, comentario_id)
    if not comentario:
        raise HTTPException(status_code=404, detail="Comentário não encontrado.")
    return comentario

@router.put("/comentarios/{comentario_id}", response_model=schemas.ComentarioPublic)
async def editar_comentario(
    comentario_id: int,
    comentario_update: schemas.ComentarioUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(auth.get_current_active_user)
):
    comentario = await crud.get_comentario_by_id(db, comentario_id)
    if not comentario:
        raise HTTPException(status_code=404, detail="Comentário não encontrado.")
    if getattr(current_user, "nome", None) != comentario.usuario_nome:
        tarefa = await crud.get_tarefa_by_id(db, comentario.tarefa_id)
        if not tarefa or (hasattr(current_user, "id") and getattr(current_user, "id", None) != tarefa.tcc.orientador_id):
            raise HTTPException(status_code=403, detail="Você não tem permissão para editar este comentário.")
    comentario.texto = comentario_update.texto
    comentario.data_criacao = datetime.utcnow()
    await db.commit()
    await db.refresh(comentario)
    return comentario

@router.delete("/comentarios/{comentario_id}", status_code=status.HTTP_204_NO_CONTENT)
async def excluir_comentario(
    comentario_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(auth.get_current_active_user)
):
    comentario = await crud.get_comentario_by_id(db, comentario_id)
    if not comentario:
        return  # 204 No Content
    if getattr(current_user, "nome", None) != comentario.usuario_nome:
        tarefa = await crud.get_tarefa_by_id(db, comentario.tarefa_id)
        if not tarefa or (hasattr(current_user, "id") and getattr(current_user, "id", None) != tarefa.tcc.orientador_id):
            raise HTTPException(status_code=403, detail="Você não tem permissão para excluir este comentário.")
    await crud.delete_comentario(db, comentario=comentario)
    await db.commit()
    return

