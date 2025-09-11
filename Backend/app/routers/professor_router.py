from fastapi import Body
# Endpoint para atualizar status do TCC




from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app import schemas, crud, models, auth
from app.database import get_db
from typing import List, Optional
from app.schemas import EstudanteWithTCC
import uuid
from pathlib import Path
from sqlalchemy import func
from datetime import datetime

router = APIRouter(prefix="/professors", tags=["Professors"])

UPLOAD_DIR = Path("uploads/tarefa_files")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

@router.get("/me", response_model=schemas.ProfessorPublic)
async def read_professor_me(
    current_user: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_user, models.Professor):
        raise HTTPException(status_code=403, detail="Not a professor account")
    return current_user

@router.put("/me", response_model=schemas.ProfessorPublic)
async def update_current_user(
    user_update: schemas.ProfessorUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor = Depends(auth.get_current_active_user)
):
    for field, value in user_update.dict(exclude_unset=True).items():
        setattr(current_user, field, value)
    await db.commit()
    await db.refresh(current_user)
    return current_user

@router.get("/students", response_model=List[schemas.EstudantePublic])
async def list_all_students_for_professor(
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")
    students = await crud.get_estudantes(db, skip=0, limit=1000) 
    return students

@router.post("/me/convites-orientacao", response_model=schemas.ConviteOrientacaoPublic, status_code=status.HTTP_201_CREATED)
async def convidar_aluno_para_orientacao(
    convite_in: schemas.ConviteOrientacaoCreate,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=status.HTTP_403, detail="Apenas professores podem enviar convites.")

    estudante = await crud.get_estudante_by_id(db, convite_in.estudante_id)
    if not estudante:
        raise HTTPException(status_code=404, detail=f"Estudante com ID {convite_in.estudante_id} não encontrado.")

    existing_tcc = await crud.get_tccs_by_estudante_id(db, estudante.id)
    if existing_tcc:
        raise HTTPException(status_code=400, detail="Este estudante já possui um TCC registrado.")

    existing_invite = await crud.get_pending_convite_for_estudante(db, estudante.id)
    if existing_invite:
        raise HTTPException(status_code=400, detail="Este estudante já possui um convite de orientação pendente.")
    
    novo_convite = await crud.create_convite_orientacao(db=db, convite=convite_in, professor_id=current_professor.id)
    convite_completo = await crud.get_convite_by_id(db, novo_convite.id)
    return convite_completo

@router.get("/me/convites-orientacao", response_model=List[schemas.ConviteOrientacaoPublic])
async def get_meus_convites_enviados(
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")
    convites = await crud.get_convites_by_professor_id(db, professor_id=current_professor.id)
    return convites

# Endpoint para professor ver convites recebidos dos alunos
@router.get("/me/convites-orientacao/recebidos", response_model=List[schemas.ConviteOrientacaoPublic])
async def get_convites_recebidos_professor(
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    """
    Lista todos os convites de orientação recebidos pelo professor logado.
    """
    import logging
    logger = logging.getLogger("uvicorn.error")
    logger.info(f"[DEBUG] Usuário autenticado: {current_professor}")
    logger.info(f"[DEBUG] Tipo: {type(current_professor)} | Role: {getattr(current_professor, 'role', None)} | user_type: {getattr(current_professor, 'user_type', None)}")
    if not isinstance(current_professor, models.Professor):
        logger.warning(f"[DEBUG] Usuário não é professor: {current_professor}")
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")
    convites = await crud.get_convites_by_professor_id(db, professor_id=current_professor.id)
    logger.info(f"[DEBUG] Convites retornados: {convites}")
    return convites

@router.get("/me/tccs", response_model=List[schemas.TCCPublic])
async def get_my_oriented_tccs(
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Apenas professores podem ver seus TCCs orientados.")
    tccs = await crud.get_tccs_by_orientador_id(db, orientador_id=current_professor.id)
    return tccs

@router.get("/departamento", response_model=List[schemas.ProfessorPublic])
async def list_professores_mesmo_departamento(
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor = Depends(auth.get_current_active_user)
):
    if current_user.role not in [models.UserRole.COORDENADOR, models.UserRole.ADMIN]:
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para coordenador ou admin.")
    professores = await crud.get_professores_by_departamento(db, current_user.departamento)
    return professores

@router.get("/orientandos")
async def get_orientandos(
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_user, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")
    
    # Get all students with TCCs supervised by this professor
    result = await db.execute(
        select(models.Estudante, models.TCC)
        .join(models.TCC, models.Estudante.id == models.TCC.estudante_id)
        .where(models.TCC.orientador_id == current_user.id)
        .options(selectinload(models.Estudante.tccs))
    )
    
    orientandos = []
    for estudante, tcc in result.fetchall():
        orientando_data = {
            "id": estudante.id,
            "nome": estudante.nome,
            "email": estudante.email,
            "matricula": estudante.matricula,
            "turma": estudante.turma,
            "telefone": estudante.telefone,
            "curso_id": estudante.curso_id,
            "status": estudante.status.value if estudante.status else "ATIVO",
            "arquivado": estudante.arquivado,
            "tcc": {
                "id": tcc.id,
                "titulo": tcc.titulo,
                "descricao": tcc.descricao,
                "status": tcc.status
            } if tcc else None
        }
        orientandos.append(orientando_data)
    
    return orientandos

@router.post("/tccs/{tcc_id}/tarefas", response_model=schemas.TarefaPublic, status_code=status.HTTP_201_CREATED)
async def create_task_for_tcc(
    tcc_id: int,
    titulo: str = Form(...),
    descricao: str = Form(...),
    status: str = Form(...),
    file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")

    tcc = await crud.get_tcc_by_id(db, tcc_id)
    if not tcc:
        raise HTTPException(status_code=404, detail="TCC não encontrado.")
    if tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode criar tarefas para os TCCs que orienta.")

    tarefa_in = schemas.TarefaCreate(titulo=titulo, descricao=descricao, status=status)
    tarefa = await crud.create_tarefa(db=db, tarefa_in=tarefa_in, tcc_id=tcc_id)
    await db.flush()
    tarefa_id = tarefa.id

    if file:
        unique_filename = f"{uuid.uuid4()}_{file.filename}"
        file_path = UPLOAD_DIR / unique_filename
        with open(file_path, "wb") as buffer:
            buffer.write(await file.read())
        arquivo_in = schemas.ArquivoCreate(
            nome_arquivo=file.filename,
            caminho_arquivo=f"uploads/tarefa_files/{unique_filename}"
        )
        await crud.create_arquivo(db, arquivo=arquivo_in, tarefa_id=tarefa_id)

    await db.commit()

    result = await db.execute(
        select(models.Tarefa)
        .options(selectinload(models.Tarefa.arquivos))
        .where(models.Tarefa.id == tarefa_id)
    )
    tarefa_completa = result.scalars().first()
    return tarefa_completa

@router.put("/tarefas/{tarefa_id}", response_model=schemas.TarefaPublic)
async def update_task(
    tarefa_id: int,
    titulo: str = Form(...),
    descricao: str = Form(...),
    status: str = Form(...),
    file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")
        
    # Get task with related data using a single query
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.tcc),
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    tarefa = result.scalar_one_or_none()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    if tarefa.tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode editar tarefas dos TCCs que orienta.")

    # Update task fields directly
    tarefa.titulo = titulo
    tarefa.descricao = descricao
    tarefa.status = status

    # Handle file upload if provided
    if file and file.filename:
        unique_filename = f"{uuid.uuid4()}_{file.filename}"
        file_path = UPLOAD_DIR / unique_filename
        with open(file_path, "wb") as buffer:
            buffer.write(await file.read())
        arquivo_in = schemas.ArquivoCreate(
            nome_arquivo=file.filename,
            caminho_arquivo=f"uploads/tarefa_files/{unique_filename}"
        )
        await crud.create_arquivo(db, arquivo=arquivo_in, tarefa_id=tarefa_id)

    await db.commit()

    # Reload the task with its relationships
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    return result.scalar_one()

@router.patch("/tarefas/{tarefa_id}/status", response_model=schemas.TarefaPublic)
async def update_task_status(
    tarefa_id: int,
    status_update: schemas.TarefaUpdate,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")
        
    # Get task with related data
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.tcc),
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    tarefa = result.scalar_one_or_none()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    if tarefa.tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode atualizar o status de tarefas dos TCCs que orienta.")

    # Update only the status
    tarefa.status = status_update.status
    await db.commit()
    
    # Reload the task with its relationships
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    return result.scalar_one()

@router.delete("/tarefas/{tarefa_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    tarefa_id: int,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")

    # Get task with related data using a single query
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.tcc),
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    tarefa = result.scalar_one_or_none()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    if tarefa.tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode deletar tarefas dos TCCs que orienta.")
    
    # Delete related files first
    for arquivo in tarefa.arquivos:
        await db.delete(arquivo)
    
    # Delete the task
    await db.delete(tarefa)
    await db.commit()
    return

@router.get("/arquivos/{arquivo_id}/download")
async def download_arquivo(
    arquivo_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor | models.Estudante = Depends(auth.get_current_active_user)
):
    """Permite download de arquivos para professores e alunos autorizados"""
    
    # Get arquivo with related data
    stmt = select(models.Arquivo).options(
        selectinload(models.Arquivo.tarefa).selectinload(models.Tarefa.tcc)
    ).where(models.Arquivo.id == arquivo_id)
    result = await db.execute(stmt)
    arquivo = result.scalar_one_or_none()
    
    if not arquivo:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    
    # Check permissions
    is_orientador = isinstance(current_user, models.Professor) and arquivo.tarefa.tcc.orientador_id == current_user.id
    is_aluno = isinstance(current_user, models.Estudante) and arquivo.tarefa.tcc.estudante_id == current_user.id
    
    if not (is_orientador or is_aluno):
        raise HTTPException(status_code=403, detail="Você não tem permissão para baixar este arquivo.")
    
    # Check if file exists
    file_path = Path(arquivo.caminho_arquivo)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Arquivo físico não encontrado.")
    
    return FileResponse(
        path=str(file_path),
        filename=arquivo.nome_arquivo,
        media_type='application/octet-stream'
    )

@router.get("/arquivos/{arquivo_id}/download")
async def download_arquivo_professor(
    arquivo_id: int,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    """Permite que o professor baixe arquivos anexados às tarefas de seus orientandos"""
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")

    # Get arquivo with related data
    stmt = select(models.Arquivo).options(
        selectinload(models.Arquivo.tarefa).selectinload(models.Tarefa.tcc)
    ).where(models.Arquivo.id == arquivo_id)
    result = await db.execute(stmt)
    arquivo = result.scalar_one_or_none()
    
    if not arquivo:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    
    # Check if professor is the orientador of the TCC
    if arquivo.tarefa.tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode baixar arquivos de seus orientandos.")
    
    file_path = Path(arquivo.caminho_arquivo)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Arquivo físico não encontrado.")
    
    return FileResponse(
        path=str(file_path),
        filename=arquivo.nome_arquivo,
        media_type='application/octet-stream'
    )

@router.get("/tarefas/{tarefa_id}/arquivos", response_model=List[schemas.ArquivoPublic])
async def get_task_files(
    tarefa_id: int,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    """Permite que o professor visualize os arquivos enviados pelos alunos para uma tarefa"""
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")
        
    # Get task with related data using a single query
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.tcc),
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    tarefa = result.scalar_one_or_none()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    if tarefa.tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode visualizar arquivos de tarefas dos TCCs que orienta.")
    
    return tarefa.arquivos

@router.delete("/arquivos/{arquivo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_arquivo(
    arquivo_id: int,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    """Permite que o professor exclua arquivos de tarefas dos TCCs que orienta"""
    if not isinstance(current_professor, models.Professor):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para professores.")

    # Get arquivo with related data
    stmt = select(models.Arquivo).options(
        selectinload(models.Arquivo.tarefa).selectinload(models.Tarefa.tcc)
    ).where(models.Arquivo.id == arquivo_id)
    result = await db.execute(stmt)
    arquivo = result.scalar_one_or_none()
    
    if not arquivo:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    
    # Check if professor is the orientador of the TCC
    if arquivo.tarefa.tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode excluir arquivos de seus orientandos.")
    
    # Delete physical file if it exists
    file_path = Path(arquivo.caminho_arquivo)
    if file_path.exists():
        try:
            file_path.unlink()
        except Exception as e:
            # Log the error but don't fail the database deletion
            print(f"Warning: Could not delete physical file {file_path}: {e}")
    
    # Delete the arquivo record from database
    await db.delete(arquivo)
    await db.commit()
    return

@router.get("/tccs/{tcc_id}/tarefas", response_model=List[schemas.TarefaPublic])
async def get_tasks_for_tcc(
    tcc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor | models.Estudante = Depends(auth.get_current_active_user)
):
    # Get TCC first to check permissions
    stmt_tcc = select(models.TCC).where(models.TCC.id == tcc_id)
    result_tcc = await db.execute(stmt_tcc)
    tcc = result_tcc.scalar_one_or_none()
    
    if not tcc:
        raise HTTPException(status_code=404, detail="TCC não encontrado.")
    
    # Check permissions
    is_orientador = isinstance(current_user, models.Professor) and tcc.orientador_id == current_user.id
    is_aluno = isinstance(current_user, models.Estudante) and tcc.estudante_id == current_user.id
    
    if not (is_orientador or is_aluno):
        raise HTTPException(status_code=403, detail="Você não tem permissão para visualizar as tarefas deste TCC.")
    
    # Get all tasks for this TCC with files loaded
    stmt_tarefas = select(models.Tarefa).options(
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.tcc_id == tcc_id).order_by(models.Tarefa.id.desc())
    
    result_tarefas = await db.execute(stmt_tarefas)
    tarefas = result_tarefas.scalars().all()
    
    return tarefas

@router.get("/debug/tccs/{tcc_id}")
async def debug_tcc_info(
    tcc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: models.Professor | models.Estudante = Depends(auth.get_current_active_user)
):
    """Endpoint de debug para verificar informações do TCC e suas tarefas"""
    
    # Get TCC info
    stmt_tcc = select(models.TCC).where(models.TCC.id == tcc_id)
    result_tcc = await db.execute(stmt_tcc)
    tcc = result_tcc.scalar_one_or_none()
    
    # Get all tasks for this TCC
    stmt_tarefas = select(models.Tarefa).where(models.Tarefa.tcc_id == tcc_id)
    result_tarefas = await db.execute(stmt_tarefas)
    tarefas = result_tarefas.scalars().all()
    
    # Get user info
    user_info = {
        "user_id": current_user.id,
        "user_type": "Professor" if isinstance(current_user, models.Professor) else "Estudante",
        "user_name": current_user.nome
    }
    
    return {
        "tcc_id": tcc_id,
        "tcc_exists": tcc is not None,
        "tcc_info": {
            "id": tcc.id if tcc else None,
            "orientador_id": tcc.orientador_id if tcc else None,
            "estudante_id": tcc.estudante_id if tcc else None,
            "titulo": tcc.titulo if tcc else None
        } if tcc else None,
        "tasks_count": len(tarefas),
        "tasks": [
            {
                "id": t.id,
                "titulo": t.titulo,
                "status": t.status,
                "tcc_id": t.tcc_id
            } for t in tarefas
        ],
        "user_info": user_info,
        "permissions": {
            "is_orientador": isinstance(current_user, models.Professor) and tcc and tcc.orientador_id == current_user.id,
            "is_aluno": isinstance(current_user, models.Estudante) and tcc and tcc.estudante_id == current_user.id
        }
    }

@router.post("/convites-orientacao/{convite_id}/aceitar", response_model=schemas.ConviteRespostaPublic)
async def aceitar_convite_e_criar_tcc(
    convite_id: int,
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    # Buscar convite com relacionamentos carregados
    stmt = select(models.OrientacaoConvite).options(
        selectinload(models.OrientacaoConvite.professor),
        selectinload(models.OrientacaoConvite.estudante)
    ).where(models.OrientacaoConvite.id == convite_id)
    result = await db.execute(stmt)
    convite = result.scalar_one_or_none()
    if not convite:
        raise HTTPException(status_code=404, detail="Convite não encontrado.")
    if convite.status != models.StatusConvite.PENDENTE:
        raise HTTPException(status_code=400, detail="Convite já respondido.")
    if convite.professor_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Convite não pertence ao professor logado.")

    # Aceitar convite
    convite.status = models.StatusConvite.ACEITO
    convite.data_resposta = datetime.utcnow()  # <-- CORRIGIDO
    await db.commit()
    await db.refresh(convite)

    # Criar TCC para o estudante
    tcc = await crud.create_tcc_for_convite(db, convite)
    await crud.sincronizar_kanban_tarefas(db, tcc.id)

    # Carregue o TCC com selectinload se necessário
    stmt_tcc = select(models.TCC).where(models.TCC.id == tcc.id)
    result_tcc = await db.execute(stmt_tcc)
    tcc_loaded = result_tcc.scalar_one_or_none()

    return schemas.ConviteRespostaPublic(convite=convite, tcc=tcc_loaded)



@router.patch("/tccs/{tcc_id}", response_model=schemas.TCCPublic)
async def atualizar_status_tcc(
    tcc_id: int,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    current_professor: models.Professor = Depends(auth.get_current_active_user)
):
    status = body.get("status")
    if not status:
        raise HTTPException(status_code=422, detail="Campo 'status' é obrigatório.")
    tcc = await crud.get_tcc_by_id(db, tcc_id)
    if not tcc:
        raise HTTPException(status_code=404, detail="TCC não encontrado.")
    if tcc.orientador_id != current_professor.id:
        raise HTTPException(status_code=403, detail="Você só pode alterar TCCs que orienta.")
    tcc.status = status
    await db.commit()
    await db.refresh(tcc)
    return tcc