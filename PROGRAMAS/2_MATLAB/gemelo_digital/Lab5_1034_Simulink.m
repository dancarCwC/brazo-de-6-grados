%% LAB 5 - ETN-1034  |  Tareas 19 y 20
%  Brazo XK-LS5B, eje de la base.  Modelo identificado (velocidad, (deg/s)/Hz):
%     G(s) = K*wn^2*exp(-td*s) / (s^2 + 2*zeta*wn*s + wn^2),   P(s) = G(s)/s
%  Estado x = [theta; omega; domega/dt]  (posicion, velocidad, aceleracion de la base)
%  Entrada u = frecuencia de pulsos (Hz).  Salida y = theta (grados).
%
%  Este script (1) calcula las matrices, (2) CONSTRUYE y simula el modelo Simulink
%  'gemelo_1034.slx' (tarea 19) y (3) calcula Mc, Mo y sus rangos (tarea 20).
%  Poner en la MISMA carpeta: encoder_A500_3000_1000_2_125143.csv
clear; clc; close all;

%% ---------------- Parametros ----------------
K    = 0.0536;     % (deg/s)/Hz
wn   = 27.0;       % rad/s
zeta = 0.29;
td   = 0.074;      % s, tiempo muerto
CPG  = 2.625;      % cuentas del encoder por grado de base (calibracion Lab 4)
Ts   = 0.015;      % s, periodo de muestreo elegido en la tarea 18
CSV  = 'encoder_A500_3000_1000_2_125143.csv';
% tramos con deslizamiento de la base (excluidos del FIT, igual que en validacion_gemelo.ipynb)
VENT = [0.21 0.645; 4.24 4.32; 5.345 5.74];

%% ---------------- Tarea 19: matrices ----------------
A = [0 1 0; 0 0 1; 0 -wn^2 -2*zeta*wn];
B = [0; 0; K*wn^2];
C = [1 0 0];
D = 0;
fprintf('A =\n'); disp(A); fprintf('B =\n'); disp(B); fprintf('C =\n'); disp(C);

%% ---------------- Datos reales ----------------
T   = readtable(CSV);                         % tiempo_ms, frecuencia_hz, cuenta
tms = T.tiempo_ms; ok = mod(tms,5) == 0;      % descarta lineas danadas por el USB
tms = tms(ok); fhz = T.frecuencia_hz(ok); cnt = T.cuenta(ok);
[tms, ia] = unique(tms); fhz = fhz(ia); cnt = cnt(ia);
t   = (0.005:0.005:tms(end)/1000)';           % malla uniforme de 5 ms
thr = interp1(tms/1000, cnt/CPG, t, 'linear', 'extrap');   % posicion real (grados)
u   = interp1(tms/1000, fhz,     t, 'previous', 'extrap'); % entrada (Hz)
assignin('base','uin',[t u]);                 % From Workspace: [tiempo entrada]
assignin('base','thr_in',[t thr]);            % From Workspace: [tiempo posicion real]
assignin('base','A',A); assignin('base','B',B);
assignin('base','C',C); assignin('base','D',D);
assignin('base','td',td); assignin('base','wn',wn); assignin('base','zeta',zeta);
assignin('base','Kwn2',K*wn^2);

%% ---------------- Tarea 19: modelo Simulink ----------------
mdl = 'gemelo_1034';
if bdIsLoaded(mdl), close_system(mdl,0); end
new_system(mdl); open_system(mdl);
set_param(mdl,'Solver','ode45','StopTime',num2str(t(end)),'MaxStep','0.005');

add_block('simulink/Sources/From Workspace',  [mdl '/u (Hz)'],       'VariableName','uin',    'Position',[30 100 110 130]);
add_block('simulink/Sources/From Workspace',  [mdl '/theta real'],   'VariableName','thr_in', 'Position',[30 420 110 450]);
add_block('simulink/Continuous/Transport Delay',[mdl '/Retardo td'], 'DelayTime','td', 'InitialOutput','0', 'Position',[160 100 230 130]);

% --- Rama 1: bloque nativo State-Space ---
add_block('simulink/Continuous/State-Space', [mdl '/State-Space'], ...
    'A','A','B','B','C','C','D','D','X0','[0;0;0]', 'Position',[290 90 400 140]);
add_block('simulink/Sinks/To Workspace', [mdl '/out SS'], 'VariableName','th_ss', 'SaveFormat','Timeseries', 'Position',[600 100 680 130]);

% --- Rama 2: tres integradores continuos (x1'=x2, x2'=x3, x3'=Kwn2*u - wn^2*x2 - 2*zeta*wn*x3) ---
add_block('simulink/Math Operations/Gain', [mdl '/Kwn2'],   'Gain','Kwn2',        'Position',[290 200 340 230]);
add_block('simulink/Math Operations/Sum',  [mdl '/Suma'],   'Inputs','+--',       'Position',[380 190 410 250]);
add_block('simulink/Continuous/Integrator',[mdl '/Int x3'], 'Position',[440 200 470 230]);
add_block('simulink/Continuous/Integrator',[mdl '/Int x2'], 'Position',[500 200 530 230]);
add_block('simulink/Continuous/Integrator',[mdl '/Int x1'], 'Position',[560 200 590 230]);
add_block('simulink/Math Operations/Gain', [mdl '/wn^2'],       'Gain','wn^2',       'Position',[440 290 490 320], 'Orientation','left');
add_block('simulink/Math Operations/Gain', [mdl '/2 zeta wn'],  'Gain','2*zeta*wn',  'Position',[380 340 450 370], 'Orientation','left');
add_block('simulink/Sinks/To Workspace', [mdl '/out INT'], 'VariableName','th_int', 'SaveFormat','Timeseries', 'Position',[660 200 740 230]);

% --- Comparacion en pantalla ---
add_block('simulink/Signal Routing/Mux', [mdl '/Mux'], 'Inputs','3', 'Position',[780 250 790 330]);
add_block('simulink/Sinks/Scope', [mdl '/Scope'], 'Position',[840 275 880 305]);

% --- Conexiones ---
add_line(mdl,'u (Hz)/1','Retardo td/1');
add_line(mdl,'Retardo td/1','State-Space/1');
add_line(mdl,'State-Space/1','out SS/1');
add_line(mdl,'Retardo td/1','Kwn2/1','autorouting','on');
add_line(mdl,'Kwn2/1','Suma/1');
add_line(mdl,'Suma/1','Int x3/1');
add_line(mdl,'Int x3/1','Int x2/1');
add_line(mdl,'Int x2/1','Int x1/1');
add_line(mdl,'Int x1/1','out INT/1');
add_line(mdl,'Int x2/1','wn^2/1','autorouting','on');
add_line(mdl,'wn^2/1','Suma/2','autorouting','on');
add_line(mdl,'Int x3/1','2 zeta wn/1','autorouting','on');
add_line(mdl,'2 zeta wn/1','Suma/3','autorouting','on');
add_line(mdl,'theta real/1','Mux/1','autorouting','on');
add_line(mdl,'State-Space/1','Mux/2','autorouting','on');
add_line(mdl,'Int x1/1','Mux/3','autorouting','on');
add_line(mdl,'Mux/1','Scope/1');
save_system(mdl, [mdl '.slx']);

so    = sim(mdl, 'ReturnWorkspaceOutputs','on');
th_ss  = interp1(so.get('th_ss').Time,  squeeze(so.get('th_ss').Data),  t, 'linear', 'extrap');
th_int = interp1(so.get('th_int').Time, squeeze(so.get('th_int').Data), t, 'linear', 'extrap');

%% ---------------- Contraste con la planta real (FIT) ----------------
FIT = @(y,ym) 100*(1 - norm(y-ym)/norm(y-mean(y)));
m = t >= 0.2;                                   % se mide desde el escalon
for i = 1:size(VENT,1), m = m & ~(t >= VENT(i,1) & t < VENT(i,2)); end
ss_al  = local_realinear(t, thr, th_ss,  VENT);   % realinea tras cada tramo excluido
int_al = local_realinear(t, thr, th_int, VENT);
fprintf('\nFIT State-Space   : %5.1f %%\n', FIT(thr(m), ss_al(m)));
fprintf('FIT Integradores  : %5.1f %%   (la guia exige > 95 %%)\n', FIT(thr(m), int_al(m)));
fprintf('Diferencia maxima entre las dos ramas: %.2e grados\n', max(abs(th_ss - th_int)));

figure('Name','Gemelo 1034');
plot(t, thr, 'LineWidth',1.8); hold on; plot(t, th_ss, '--', 'LineWidth',1.2); plot(t, th_int, ':', 'LineWidth',1.2);
for i = 1:size(VENT,1), xregion_(VENT(i,:)); end
grid on; xlabel('t (s)'); ylabel('\theta (grados)');
legend('real (encoder)','Simulink: State-Space','Simulink: integradores','Location','best');
title('Gemelo en espacio de estados vs planta real (rojo: deslizamiento excluido)');

%% ---------------- Tarea 20: controlabilidad y observabilidad ----------------
Mc = [B, A*B, A^2*B];       % equivale a ctrb(A,B)
Mo = [C; C*A; C*A^2];       % equivale a obsv(A,C)
fprintf('\n--- Continuo ---\n');
fprintf('Mc =\n'); disp(Mc); fprintf('Mo =\n'); disp(Mo);
fprintf('rango(Mc) = %d   rango(Mo) = %d   (n = %d)\n', rank(Mc), rank(Mo), size(A,1));
fprintf('det(Mc) = %.1f   det(Mo) = %.1f   cond(Mc) = %.2e\n', det(Mc), det(Mo), cond(Mc));
assert(isequal(rank(Mc), rank(ctrb(A,B))) && isequal(rank(Mo), rank(obsv(A,C))));

sysd = c2d(ss(A,B,C,D), Ts, 'zoh');
fprintf('\n--- Discreto, ZOH, Ts = %g ms ---\n', 1000*Ts);
fprintf('Phi =\n'); disp(sysd.A); fprintf('Gamma =\n'); disp(sysd.B);
fprintf('rango(Mc_d) = %d   rango(Mo_d) = %d\n', rank(ctrb(sysd.A,sysd.B)), rank(obsv(sysd.A,sysd.C)));
if rank(Mc)==3 && rank(Mo)==3
    fprintf('\nConclusion: sistema completamente controlable y observable -> apto para realimentacion de estados con observador.\n');
end

%% ---------------- funciones locales ----------------
function ym = local_realinear(t, y, ym, V)
    for i = 1:size(V,1)
        k = find(t >= V(i,2), 1); if isempty(k), k = numel(t); end
        ym(k:end) = ym(k:end) + y(k) - ym(k);
    end
end
function xregion_(v)
    yl = ylim; patch([v(1) v(2) v(2) v(1)], [yl(1) yl(1) yl(2) yl(2)], 'r', 'FaceAlpha',0.12, 'EdgeColor','none');
end
