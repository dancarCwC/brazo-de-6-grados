Attribute VB_Name = "LimitesBrazo"
' =====================================================================
'  limites_brazo.bas  -  SOLIDWORKS 2026 (VBA)
'  Crea los 5 "Límite de ángulo" del brazo de 6 GDL usando, en cada
'  articulación, dos planos que CONTIENEN el eje de giro (verificado con
'  el STEP Ensamblaje3: ejes de base, hombro, codo, muñeca y pinza).
'
'  ANTES DE EJECUTAR:
'   1. Guarda una copia de Ensamblaje3.SLDASM.
'   2. Borra los 6 "Ángulo límite" que tienes ahora (selecciónalos en el
'      árbol y pulsa Supr). Así no chocan con los nuevos.
'   3. Deja abierto Ensamblaje3 como documento activo.
'  Ejecutar: Herramientas > Macro > Nueva (guardar como limites.swp),
'  en el editor: Archivo > Importar archivo > limites_brazo.bas,
'  luego F5 sobre "Main".
' =====================================================================
Option Explicit

Const PI As Double = 3.14159265358979
Dim swApp As Object
Dim swModel As Object
Dim swAssy As Object
Dim asmNombre As String
Dim informe As String

Function Rad(g As Double) As Double
    Rad = g * PI / 180#
End Function

' Selecciona un plano de referencia de un componente (nombres en español)
Function SelPlano(plano As String, comp As String, anexar As Boolean) As Boolean
    SelPlano = swModel.Extension.SelectByID2(plano & "@" & comp & "@" & asmNombre, _
                                             "PLANE", 0, 0, 0, anexar, 1, Nothing, 0)
End Function

Sub CrearLimite(nombre As String, compA As String, planoA As String, _
                compB As String, planoB As String, actual As Double, minimo As Double, maximo As Double)
    Dim ok As Boolean, err As Long, mate As Object
    swModel.ClearSelection2 True
    ok = SelPlano(planoA, compA, False)
    ok = ok And SelPlano(planoB, compB, True)
    If Not ok Then
        informe = informe & "NO se pudo seleccionar: " & planoA & "@" & compA & " / " & planoB & "@" & compB & vbCrLf
        Exit Sub
    End If
    ' swMateANGLE = 6 ; swMateAlignCLOSEST = 2 ; ángulos en radianes
    Set mate = swAssy.AddMate5(6, 2, False, 0, 0, 0, 1, 1, Rad(actual), Rad(maximo), Rad(minimo), _
                               False, False, 0, err)
    If mate Is Nothing Then
        informe = informe & nombre & ": error " & err & vbCrLf
    Else
        informe = informe & nombre & ": creado (" & minimo & "° a " & maximo & "°)" & vbCrLf
    End If
    swModel.ClearSelection2 True
End Sub

Sub Main()
    Set swApp = Application.SldWorks
    Set swModel = swApp.ActiveDoc
    If swModel Is Nothing Then MsgBox "Abre Ensamblaje3 primero.": Exit Sub
    If swModel.GetType <> 2 Then MsgBox "El documento activo no es un ensamblaje.": Exit Sub
    Set swAssy = swModel
    asmNombre = swModel.GetTitle
    If InStr(asmNombre, ".") > 0 Then asmNombre = Left(asmNombre, InStrRev(asmNombre, ".") - 1)

    '            nombre        pieza A       plano A          pieza B          plano B          actual  mín   máx
    CrearLimite "Base",      "base-2",     "Alzado",        "joint1-1",      "Vista lateral", 89.7,   0,  180   ' ±90° del giro de la torre
    CrearLimite "Hombro",    "joint1-1",   "Planta",        "joint21-1",     "Vista lateral", 58.5,   0,   90   ' brazo grande: horizontal a vertical
    CrearLimite "Codo",      "joint21-1",  "Vista lateral", "joint33-1",     "Vista lateral", 43,     0,   90   ' 90° del brazo pequeño
    CrearLimite "Muneca",    "joint33-1",  "Vista lateral", "joint4-1",      "Alzado",        79.7,  15,  165   ' ±75° respecto al antebrazo (150° en total)
    CrearLimite "Pinza",     "joint5c1-1", "Planta",        "joint5c12-5",   "Alzado",        8.5,    0,   30   ' ajustar con detección de colisiones
    ' Giro de muñeca (joint4 - joint5): 360°, se deja SIN límite.

    swModel.EditRebuild3
    MsgBox informe, vbInformation, "Límites del brazo"
End Sub
