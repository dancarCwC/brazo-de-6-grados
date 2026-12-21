% construir_gemelo_simulink.m - Crea y simula el gemelo digital en Simulink
% Genera gemelo_simulink_eje1.slx con tres ramas alimentadas por la entrada real del CSV:
%   1) G2(s) + integrador            (2do orden, continuo)
%   2) G1(s) + retardo + integrador  (1er orden con tiempo muerto, continuo)
%   3) ZOH + P2(z)                   (modelo discreto con Ts = 15 ms)
% y las compara con la posicion medida (scope y FIT). Requiere MATLAB con Simulink.
clear; clc; parametros_base;
archivo = fullfile('..', 'ensayo', 'pruebas', 'prueba_27_1225Hz_L.csv');   % prueba a reproducir
M = dlmread(archivo, ',', 1, 0);
t = M(:,1); u = M(:,2); th = M(:,4);
u_data = [0 0; t u];                 % [tiempo entrada] para From Workspace
y_data = [0 0; t th];                % posicion medida para el scope
% P2(z) con ZOH (ver discretizacion_zoh.m)
P2z_num = [2.0235e-05 7.5766e-05 1.7988e-05];
P2z_den = [1 -2.646451 2.437101 -0.790650];

mdl = 'gemelo_simulink_eje1';   % distinto de gemelo_base_eje1.m para no sombrear el script
if bdIsLoaded(mdl), close_system(mdl, 0); end
if exist([mdl '.slx'], 'file'), delete([mdl '.slx']); end
new_system(mdl); open_system(mdl);
set_param(mdl, 'Solver', 'ode45', 'StopTime', num2str(t(end)), 'MaxStep', '1e-3', ...
          'ReturnWorkspaceOutputs', 'on');

ab = @(lib, nombre, pos, varargin) add_block(lib, [mdl '/' nombre], 'Position', pos, varargin{:});
ab('simulink/Sources/From Workspace', 'u', [30 150 110 180], 'VariableName', 'u_data', ...
   'Interpolate', 'off', 'OutputAfterFinalValue', 'Holding final value');
ab('simulink/Sources/From Workspace', 'theta_medida', [30 330 110 360], 'VariableName', 'y_data', ...
   'Interpolate', 'on', 'OutputAfterFinalValue', 'Holding final value');
% rama 1: 2do orden
ab('simulink/Continuous/Transfer Fcn', 'G2', [200 40 320 80], 'Numerator', 'G2_num', 'Denominator', 'G2_den');
ab('simulink/Continuous/Integrator', 'Int2', [370 45 400 75]);
% rama 2: 1er orden con retardo
ab('simulink/Continuous/Transfer Fcn', 'G1', [200 130 320 170], 'Numerator', 'G1_num', 'Denominator', 'G1_den');
ab('simulink/Continuous/Transport Delay', 'Retardo', [350 135 400 165], 'DelayTime', 'td');
ab('simulink/Continuous/Integrator', 'Int1', [440 135 470 165]);
% rama 3: discreta
ab('simulink/Discrete/Zero-Order Hold', 'ZOH', [200 225 240 255], 'SampleTime', 'Ts');
ab('simulink/Discrete/Discrete Transfer Fcn', 'P2z', [290 220 420 260], 'Numerator', 'P2z_num', ...
   'Denominator', 'P2z_den', 'SampleTime', 'Ts');
% salidas
ab('simulink/Sinks/To Workspace', 'theta_G2', [560 40 640 70],  'VariableName', 'theta_G2', 'SaveFormat', 'Timeseries');
ab('simulink/Sinks/To Workspace', 'theta_G1', [560 130 640 160], 'VariableName', 'theta_G1', 'SaveFormat', 'Timeseries');
ab('simulink/Sinks/To Workspace', 'theta_z',  [560 225 640 255], 'VariableName', 'theta_z',  'SaveFormat', 'Timeseries');
ab('simulink/Signal Routing/Mux', 'Mux', [680 150 685 330], 'Inputs', '4');
ab('simulink/Sinks/Scope', 'Comparacion', [730 220 770 260]);

al = @(a, b) add_line(mdl, a, b, 'autorouting', 'on');
al('u/1', 'G2/1'); al('G2/1', 'Int2/1'); al('Int2/1', 'theta_G2/1');
al('u/1', 'G1/1'); al('G1/1', 'Retardo/1'); al('Retardo/1', 'Int1/1'); al('Int1/1', 'theta_G1/1');
al('u/1', 'ZOH/1'); al('ZOH/1', 'P2z/1'); al('P2z/1', 'theta_z/1');
al('Int2/1', 'Mux/1'); al('Int1/1', 'Mux/2'); al('P2z/1', 'Mux/3'); al('theta_medida/1', 'Mux/4');
al('Mux/1', 'Comparacion/1');
save_system(mdl);

% ---------------- simulacion y FIT ----------------
out = sim(mdl);
s2 = out.get('theta_G2'); s1 = out.get('theta_G1'); sz = out.get('theta_z');
y2 = interp1(s2.Time, squeeze(s2.Data), t);
y1 = interp1(s1.Time, squeeze(s1.Data), t);
yz = interp1(sz.Time, squeeze(sz.Data), t, 'previous');
fprintf('FIT G2 = %.1f %%   FIT G1 = %.1f %%   FIT P2(z) = %.1f %%\n', ...
        indice_fit(th, y2), indice_fit(th, y1), indice_fit(th, yz));
figure; plot(t, th, 'k', 'LineWidth', 2); hold on; plot(t, y2, t, y1, '--'); stairs(t, yz);
grid on; xlabel('Tiempo (s)'); ylabel('\theta (grados)');
legend('medido', 'G2 continuo', 'G1 continuo', 'P2(z) discreto', 'Location', 'northwest');
