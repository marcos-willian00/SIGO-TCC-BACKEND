from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List
from app import schemas, crud, models, auth
from app.database import get_db

router = APIRouter(prefix="/admin", tags=["Admin"])

@router.get("/users/students", response_model=List[schemas.EstudantePublic])
async def list_students(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_admin_user) # Protect endpoint
):
    students = await crud.get_estudantes(db, skip=skip, limit=limit)
    return students

@router.get("/users/professors", response_model=List[schemas.ProfessorPublic])
async def list_professors(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_admin_user)
):
    professors = await crud.get_professores(db, skip=skip, limit=limit)
    return professors

@router.post("/cursos", response_model=schemas.CursoPublic, status_code=status.HTTP_201_CREATED)
async def create_new_curso(
    curso_in: schemas.CursoCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_admin_user)
):
    db_curso = await crud.get_curso_by_nome(db, nome_curso=curso_in.nome_curso)
    if db_curso:
        raise HTTPException(status_code=400, detail=f"Curso com nome '{curso_in.nome_curso}' já existe.")
    return await crud.create_curso(db=db, curso=curso_in)

@router.put("/cursos/{curso_id}/assign-coordenador/{professor_id}", response_model=schemas.CursoPublic)
async def assign_coordenador(
    curso_id: int,
    professor_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_admin_user)
):
    try:
        print(f"DEBUG: Iniciando atribuição - Curso ID: {curso_id}, Professor ID: {professor_id}")
        
        # Verificar se professor existe
        professor_to_assign = await crud.get_professor_by_id(db, professor_id)
        if not professor_to_assign:
            print(f"DEBUG: Professor {professor_id} não encontrado")
            raise HTTPException(status_code=404, detail=f"Professor with ID {professor_id} not found.")

        # Verificar se curso existe
        curso = await crud.get_curso_by_id(db, curso_id)
        if not curso:
            print(f"DEBUG: Curso {curso_id} não encontrado")
            raise HTTPException(status_code=404, detail=f"Curso with ID {curso_id} not found.")

        print(f"DEBUG: Professor atual role: {professor_to_assign.role}")
        print(f"DEBUG: Curso atual coordenador_id: {curso.coordenador_id}")

        # Fazer ambas as operações em uma única transação
        # 1. Promover professor para coordenador se necessário
        if professor_to_assign.role == models.UserRole.PROFESSOR:
            print(f"DEBUG: Promovendo professor {professor_id} para coordenador")
            professor_to_assign.role = models.UserRole.COORDENADOR

        # 2. Atribuir coordenador ao curso
        print(f"DEBUG: Atribuindo professor {professor_id} ao curso {curso_id}")
        curso.coordenador_id = professor_id
        
        # Commit único para ambas as operações
        await db.commit()
        await db.refresh(curso)
        
        # Carregar o relacionamento coordenador explicitamente
        if curso.coordenador_id:
            from sqlalchemy.orm import selectinload
            from sqlalchemy import select
            
            stmt = select(models.Curso).options(selectinload(models.Curso.coordenador)).where(models.Curso.id_curso == curso_id)
            result = await db.execute(stmt)
            curso_with_coordenador = result.scalar_one()
        else:
            curso_with_coordenador = curso
        
        print(f"DEBUG: Atribuição concluída com sucesso")
        return curso_with_coordenador
        
    except HTTPException:
        print(f"DEBUG: HTTPException capturada")
        await db.rollback()
        raise
    except Exception as e:
        print(f"DEBUG: Erro interno: {str(e)}")
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Erro interno ao atribuir coordenador: {str(e)}")

@router.get("/cursos", response_model=List[schemas.CursoPublic])
async def list_all_cursos(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    # No admin protection for listing courses, assuming it's public or for authenticated users
    # current_user: models.Professor | models.Estudante = Depends(auth.get_current_active_user) 
):
    cursos = await crud.get_cursos(db, skip=skip, limit=limit)
    return cursos

@router.put("/cursos/{curso_id}", response_model=schemas.CursoPublic)
async def update_curso(
    curso_id: int,
    curso_in: schemas.CursoCreate,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_admin_user)
):
    db_curso = await crud.get_curso_by_id(db, curso_id)
    if not db_curso:
        raise HTTPException(status_code=404, detail="Curso não encontrado.")
    return await crud.update_curso(db, curso_id, curso_in)

@router.delete("/cursos/{curso_id}", status_code=204)
async def delete_curso(
    curso_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_admin_user)
):
    curso = await crud.get_curso_by_id(db, curso_id)
    if not curso:
        raise HTTPException(status_code=404, detail="Curso não encontrado.")
    await db.delete(curso)
    await db.commit()
    return

# Rotas para gerenciar alunos arquivados
@router.get("/estudantes", response_model=List[schemas.EstudantePublic])
async def get_all_estudantes(
    arquivados: bool = False,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_coordenador_or_admin_user)
):
    """Lista todos os estudantes (ativos ou arquivados)"""
    stmt = select(models.Estudante).where(models.Estudante.arquivado == arquivados)
    result = await db.execute(stmt)
    estudantes = result.scalars().all()
    return estudantes

@router.patch("/estudantes/{estudante_id}/arquivar", status_code=200)
async def arquivar_estudante(
    estudante_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_coordenador_or_admin_user)
):
    """Arquiva um estudante (impede login)"""
    stmt = select(models.Estudante).where(models.Estudante.id == estudante_id)
    result = await db.execute(stmt)
    estudante = result.scalar_one_or_none()
    
    if not estudante:
        raise HTTPException(status_code=404, detail="Estudante não encontrado.")
    
    if estudante.arquivado:
        raise HTTPException(status_code=400, detail="Estudante já está arquivado.")
    
    estudante.arquivado = True
    await db.commit()
    return {"message": "Estudante arquivado com sucesso."}

@router.patch("/estudantes/{estudante_id}/desarquivar", status_code=200)
async def desarquivar_estudante(
    estudante_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: models.Professor = Depends(auth.get_current_coordenador_or_admin_user)
):
    """Desarquiva um estudante (permite login novamente)"""
    stmt = select(models.Estudante).where(models.Estudante.id == estudante_id)
    result = await db.execute(stmt)
    estudante = result.scalar_one_or_none()
    
    if not estudante:
        raise HTTPException(status_code=404, detail="Estudante não encontrado.")
    
    if not estudante.arquivado:
        raise HTTPException(status_code=400, detail="Estudante não está arquivado.")
    
    estudante.arquivado = False
    await db.commit()
    return {"message": "Estudante desarquivado com sucesso."}


@router.put("/profile", response_model=schemas.ProfessorPublic)
async def update_admin_profile(
    profile_data: schemas.ProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor = Depends(auth.get_current_coordenador_or_admin_user)
):
    """Atualizar perfil do admin."""
    try:
        # Atualizar os dados do perfil
        current_user.nome = profile_data.nome
        if profile_data.telefone is not None:
            current_user.telefone = profile_data.telefone
        
        await db.commit()
        await db.refresh(current_user)
        return current_user
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Erro ao atualizar perfil.")