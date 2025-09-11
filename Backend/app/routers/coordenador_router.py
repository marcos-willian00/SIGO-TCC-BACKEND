from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from typing import List
from app import schemas, crud, models, auth
from app.database import get_db

router = APIRouter(prefix="/coordenador", tags=["Coordenador"])

@router.get("/alunos", response_model=List[schemas.EstudantePublic])
async def get_alunos_departamento(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_coordenador: models.Professor = Depends(auth.get_current_coordenador_user)
):
    """
    Retorna todos os alunos do curso coordenado pelo coordenador atual.
    """
    try:
        # Buscar o curso que o coordenador atual coordena
        stmt = select(models.Curso).where(models.Curso.coordenador_id == current_coordenador.id)
        result = await db.execute(stmt)
        curso = result.scalar_one_or_none()
        
        if not curso:
            raise HTTPException(
                status_code=404, 
                detail="Nenhum curso encontrado para este coordenador"
            )
        
        # Buscar todos os estudantes deste curso, incluindo arquivados e não arquivados
        stmt = select(models.Estudante).options(
            selectinload(models.Estudante.curso)
        ).where(
            models.Estudante.curso_id == curso.id_curso
        ).offset(skip).limit(limit)
        
        result = await db.execute(stmt)
        estudantes = result.scalars().all()
        
        return estudantes
        
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Erro ao buscar alunos do departamento: {str(e)}"
        )

@router.get("/alunos/ativos", response_model=List[schemas.EstudantePublic])
async def get_alunos_ativos_departamento(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_coordenador: models.Professor = Depends(auth.get_current_coordenador_user)
):
    """
    Retorna apenas os alunos ativos (não arquivados) do curso coordenado pelo coordenador atual.
    """
    try:
        # Buscar o curso que o coordenador atual coordena
        stmt = select(models.Curso).where(models.Curso.coordenador_id == current_coordenador.id)
        result = await db.execute(stmt)
        curso = result.scalar_one_or_none()
        
        if not curso:
            raise HTTPException(
                status_code=404, 
                detail="Nenhum curso encontrado para este coordenador"
            )
        
        # Buscar apenas os estudantes ativos (não arquivados) deste curso
        stmt = select(models.Estudante).options(
            selectinload(models.Estudante.curso)
        ).where(
            models.Estudante.curso_id == curso.id_curso,
            models.Estudante.arquivado == False
        ).offset(skip).limit(limit)
        
        result = await db.execute(stmt)
        estudantes = result.scalars().all()
        
        return estudantes
        
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Erro ao buscar alunos ativos do departamento: {str(e)}"
        )

@router.get("/professores", response_model=List[schemas.ProfessorPublic])
async def get_professores(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_coordenador: models.Professor = Depends(auth.get_current_coordenador_user)
):
    """
    Retorna todos os professores cadastrados no sistema.
    Coordenadores podem visualizar todos os professores para fins de coordenação.
    """
    try:
        stmt = select(models.Professor).offset(skip).limit(limit)
        result = await db.execute(stmt)
        professores = result.scalars().all()
        
        return professores
        
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Erro ao buscar professores: {str(e)}"
        )

@router.get("/professores/departamento", response_model=List[schemas.ProfessorPublic])
async def get_professores_departamento(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_coordenador: models.Professor = Depends(auth.get_current_coordenador_user)
):
    """
    Retorna todos os professores do mesmo departamento do coordenador atual.
    """
    try:
        # Buscar professores do mesmo departamento
        stmt = select(models.Professor).where(
            models.Professor.departamento == current_coordenador.departamento
        ).offset(skip).limit(limit)
        
        result = await db.execute(stmt)
        professores = result.scalars().all()
        
        return professores
        
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Erro ao buscar professores do departamento: {str(e)}"
        )

@router.get("/curso/info", response_model=schemas.CursoPublic)
async def get_curso_info(
    db: AsyncSession = Depends(get_db),
    current_coordenador: models.Professor = Depends(auth.get_current_coordenador_user)
):
    """
    Retorna informações do curso coordenado pelo coordenador atual.
    """
    try:
        # Buscar o curso que o coordenador atual coordena
        stmt = select(models.Curso).options(
            selectinload(models.Curso.coordenador)
        ).where(models.Curso.coordenador_id == current_coordenador.id)
        
        result = await db.execute(stmt)
        curso = result.scalar_one_or_none()
        
        if not curso:
            raise HTTPException(
                status_code=404, 
                detail="Nenhum curso encontrado para este coordenador"
            )
        
        return curso
        
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Erro ao buscar informações do curso: {str(e)}"
        )

@router.put("/alunos/{estudante_id}/arquivar")
async def arquivar_estudante(
    estudante_id: int,
    db: AsyncSession = Depends(get_db),
    current_coordenador: models.Professor = Depends(auth.get_current_coordenador_user)
):
    """
    Permite ao coordenador arquivar um estudante do seu curso.
    """
    try:
        # Verificar se o estudante existe e pertence ao curso do coordenador
        stmt = select(models.Estudante).options(
            selectinload(models.Estudante.curso)
        ).where(models.Estudante.id == estudante_id)
        
        result = await db.execute(stmt)
        estudante = result.scalar_one_or_none()
        
        if not estudante:
            raise HTTPException(status_code=404, detail="Estudante não encontrado")
        
        # Verificar se o coordenador tem permissão para arquivar este estudante
        # Buscar o curso do coordenador
        stmt_curso = select(models.Curso).where(models.Curso.coordenador_id == current_coordenador.id)
        result_curso = await db.execute(stmt_curso)
        curso_coordenador = result_curso.scalar_one_or_none()
        
        if not curso_coordenador or estudante.curso_id != curso_coordenador.id_curso:
            raise HTTPException(
                status_code=403, 
                detail="Você só pode arquivar estudantes do seu curso"
            )
        
        # Arquivar o estudante
        estudante.arquivado = True
        await db.commit()
        
        return {"message": f"Estudante {estudante.nome} foi arquivado com sucesso"}
        
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500, 
            detail=f"Erro ao arquivar estudante: {str(e)}"
        )

@router.put("/alunos/{estudante_id}/desarquivar")
async def desarquivar_estudante(
    estudante_id: int,
    db: AsyncSession = Depends(get_db),
    current_coordenador: models.Professor = Depends(auth.get_current_coordenador_user)
):
    """
    Permite ao coordenador desarquivar um estudante do seu curso.
    """
    try:
        # Verificar se o estudante existe e pertence ao curso do coordenador
        stmt = select(models.Estudante).options(
            selectinload(models.Estudante.curso)
        ).where(models.Estudante.id == estudante_id)
        
        result = await db.execute(stmt)
        estudante = result.scalar_one_or_none()
        
        if not estudante:
            raise HTTPException(status_code=404, detail="Estudante não encontrado")
        
        # Verificar se o coordenador tem permissão para desarquivar este estudante
        # Buscar o curso do coordenador
        stmt_curso = select(models.Curso).where(models.Curso.coordenador_id == current_coordenador.id)
        result_curso = await db.execute(stmt_curso)
        curso_coordenador = result_curso.scalar_one_or_none()
        
        if not curso_coordenador or estudante.curso_id != curso_coordenador.id_curso:
            raise HTTPException(
                status_code=403, 
                detail="Você só pode desarquivar estudantes do seu curso"
            )
        
        # Desarquivar o estudante
        estudante.arquivado = False
        await db.commit()
        
        return {"message": f"Estudante {estudante.nome} foi desarquivado com sucesso"}
        
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=500, 
            detail=f"Erro ao desarquivar estudante: {str(e)}"
        )

@router.get("/professores/com-tccs", response_model=List[dict])
async def get_professores_com_tccs(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_coordenador: models.Professor = Depends(auth.get_current_coordenador_or_admin_user)
):
    """
    Retorna todos os professores que têm TCCs ativos com seus respectivos orientandos.
    """
    try:
        # Buscar professores que têm TCCs ativos, incluindo dados dos TCCs e estudantes
        stmt = select(models.Professor).options(
            selectinload(models.Professor.tccs_orientados).selectinload(models.TCC.estudante)
        ).join(models.TCC, models.Professor.id == models.TCC.orientador_id).distinct().offset(skip).limit(limit)
        
        result = await db.execute(stmt)
        professores = result.scalars().all()
        
        # Formatear os dados para incluir informações dos TCCs
        professores_data = []
        for professor in professores:
            tccs_data = []
            for tcc in professor.tccs_orientados:
                tccs_data.append({
                    "id": tcc.id,
                    "titulo": tcc.titulo,
                    "status": tcc.status.value if tcc.status else "em_andamento",
                    "descricao": tcc.descricao,
                    "estudante": {
                        "id": tcc.estudante.id,
                        "nome": tcc.estudante.nome,
                        "email": tcc.estudante.email,
                        "matricula": tcc.estudante.matricula
                    } if tcc.estudante else None
                })
            
            professores_data.append({
                "id": professor.id,
                "nome": professor.nome,
                "email": professor.email,
                "departamento": professor.departamento,
                "total_tccs": len(tccs_data),
                "tccs": tccs_data
            })
        
        return professores_data
        
    except Exception as e:
        raise HTTPException(
            status_code=500, 
            detail=f"Erro ao buscar professores com TCCs: {str(e)}"
        )
