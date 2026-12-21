% parametros_base.m - Modelo identificado de la base (eje 1, lazo 101) del brazo XK-LS5B
% Laboratorio 4 (Fase 2, ETN-902). Entrada u = frecuencia de pulsos al DM542 (Hz).
% Salida: velocidad w (grados/s) o posicion theta (grados) medida con el encoder ZT-101.

K    = 0.0527;    % ganancia (grados/s)/Hz  (18.98 pulsos por grado de la base)
tau  = 0.0072;    % s, constante de tiempo del modelo de 1er orden
td   = 0.025;     % s, tiempo muerto del modelo de 1er orden
wn   = 27;        % rad/s, frecuencia natural del modelo de 2do orden
zeta = 0.29;      % amortiguamiento del modelo de 2do orden
Ts   = 0.015;     % s, periodo de muestreo elegido en la tarea 18 (ver discretizacion_zoh.m)

% Polinomios (velocidad: G1, G2; posicion: se agrega un integrador)
G1_num = K;            G1_den = [tau 1];
G2_num = K*wn^2;       G2_den = [1 2*zeta*wn wn^2];
P1_num = K;            P1_den = [tau 1 0];
P2_num = K*wn^2;       P2_den = [1 2*zeta*wn wn^2 0];
