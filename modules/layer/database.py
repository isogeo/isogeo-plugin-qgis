# -*- coding: utf-8 -*-
#! python3  # noqa: E265

# Standard library
import logging
import re
from configparser import ConfigParser
from pathlib import Path
from os import environ

# PyQT
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon, QCursor
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QAbstractButton,
)

# PyQGIS
from qgis.core import QgsDataSourceUri

try:
    from qgis.core import Qgis
except ImportError:
    from qgis.core import QGis as Qgis

# UI classes
from ...ui.db_connections.dlg_db_connections import Isogeodb_connections

# ############################################################################
# ########## Globals ###############
# ##################################

from .. import PLG_LOGGER_NAME

qgis_full_version_int = Qgis.QGIS_VERSION_INT // 100

logger = logging.getLogger(PLG_LOGGER_NAME)

# DBMS dependencies
dbms_specifics_resources = {}
try:
    from db_manager.db_plugins.postgis.connector import PostGisDBConnector
    from db_manager.db_plugins.postgis.plugin import PostGisDBPlugin

    ico_pgis = QIcon(":/images/themes/default/mIconPostgis.svg")
    dbms_specifics_resources["PostgreSQL"] = {
        "invalid_key": "isogeo/settings/invalid_pgdb_conn",
        "prefered_key": "isogeo/settings/prefered_pgdb_conn",
        "label": "PostGIS",
        "windowIcon": ico_pgis,
    }

    pgis_available = 1
    pgis_error = 0
except Exception as e:
    pgis_available = 0
    pgis_error = e

try:
    from qgis.PyQt.QtSql import QSqlField as _QSqlField

    if not hasattr(_QSqlField, "type"):
        # Qt6: QSqlField.type() was removed; add compatibility shim for QGIS db_manager Oracle connector.
        # NOTE: This patch applies to ALL QSqlField instances in the QGIS process (including other plugins).
        # The global scope is intentional: it covers the db_manager Oracle connector used by QGIS itself.
        _QSqlField.type = lambda self: self.metaType().id()
except ImportError:
    pass

try:
    from db_manager.db_plugins.oracle.connector import OracleDBConnector

    ico_ora = QIcon(":/images/themes/default/mIconOracle.svg")
    dbms_specifics_resources["Oracle"] = {
        "invalid_key": "isogeo/settings/invalid_ora_conn",
        "prefered_key": "isogeo/settings/prefered_ora_conn",
        "label": "Oracle",
        "windowIcon": ico_ora,
    }

    ora_sys_owner = "('ANONYMOUS','CTXSYS','DBSNMP','EXFSYS','LBACSYS','MDSYS','MGMT_VIEW','OLAPSYS','OWBSYS','ORDPLUGINS','ORDSYS','SI_INFORMTN_SCHEMA','SYS','SYSMAN','SYSTEM','TSMSYS','WK_TEST','WKPROXY','WMSYS','XDB','APEX_040000','APEX_PUBLIC_USER','DIP','FLOWS_30000','FLOWS_FILES','MDDATA','ORACLE_OCM','XS$NULL','SPATIAL_CSW_ADMIN_USR','SPATIAL_WFS_ADMIN_USR','PUBLIC','OUTLN','WKSYS','APEX_040200','GSMADMIN_INTERNAL','SDE','ORDDATA')"
    ora_geom_column_request = "select col.owner, col.table_name, col.column_name, md.srid from sys.all_tab_cols col left join user_sdo_geom_metadata md on col.table_name = md.table_name where col.data_type = 'SDO_GEOMETRY' and col.owner not in {} order by col.table_name".format(  # nosec B608
        ora_sys_owner
    )
    available_ora_datasets_request = "select DISTINCT dataset from (select CONCAT(CONCAT(sys.all_tables.owner, '.'), sys.all_tables.table_name) as dataset from sys.all_tables  where sys.all_tables.owner = '$(USERNAME)' and sys.all_tables.table_name not in ('SDE_LOGFILES', 'SDE_LOGFILE_DATA') and sys.all_tables.secondary = 'N' and sys.all_TABLES.owner not in {0} union select CONCAT(CONCAT(sys.all_views.owner, '.'), sys.all_views.view_name) as dataset from sys.all_views where  sys.all_views.owner = '$(USERNAME)' and sys.all_views.owner not in {0} union select CONCAT(CONCAT(sys.all_tab_privs.table_schema, '.'), sys.all_tab_privs.table_name) as dataset from sys.all_tab_privs where (sys.all_tab_privs.grantee = '$(USERNAME)' or sys.all_tab_privs.grantor = '$(USERNAME)') and (sys.all_tab_privs.type in ('TABLE', 'VIEW')) and sys.all_tab_privs.table_name not in ('SDE_LOGFILES', 'SDE_LOGFILE_DATA') and sys.all_tab_privs.table_name NOT LIKE 'BIN$%' and sys.all_tab_privs.table_schema not in {0})".format(  # nosec B608
        ora_sys_owner
    )

    ora_available = 1
    ora_error = 0
except Exception as e:
    ora_available = 0
    ora_error = e

# QDialog close button icons
btnBox_ico_dict = {
    QDialogButtonBox.ButtonRole.AcceptRole: QIcon(":/plugins/Isogeo/resources/save.svg"),
    QDialogButtonBox.ButtonRole.RejectRole: QIcon(":/images/themes/default/mActionRemove.svg"),
    QDialogButtonBox.ButtonRole.ResetRole: QIcon(":/plugins/Isogeo/resources/undo.svg"),
}

# https://dataedo.com/kb/query/oracle/find-all-spatial-columns


arrow_cursor = QCursor(Qt.CursorShape(0))
hourglass_cursor = QCursor(Qt.CursorShape(16))


# password value of a QgsDataSourceUri connection string: quoted (\ and ' backslash-escaped) or bare
PASSWORD_IN_URI = re.compile(r"(password=)('(?:[^'\\]|\\.)*'|\S+)")


def mask_secret(text: str, secret: str) -> str:
    """Hide passwords in a log message: any password='...' of a quoted connection string (whatever
    its escaping or its connection), then the given secret wherever else it appears."""
    text = PASSWORD_IN_URI.sub(r"\1***", text)
    return text.replace(secret, "***") if secret else text


# ############################################################################
# ########## Classes ###############
# ##################################


class DataBaseManager:
    """Basic class that holds methods used to facilitate data base connections for layer
    adding."""

    def __init__(self, trad: object = None, settings_manager: object = None):
        """Class constructor."""

        self.tr = trad
        self.settings_mng = settings_manager

        self.pgis_available = pgis_available
        self.ora_available = ora_available

        # Check PGSERVICEFILE env var value if it exists
        pgservicefile_value = environ.get("PGSERVICEFILE", None)
        if pgservicefile_value:
            self.pg_configfile_path = Path(pgservicefile_value)
            if not self.pg_configfile_path.is_file():
                logger.warning(
                    "PostGIS connections configuration file can't be used : {} is no recognized as a file.".format(
                        str(self.pg_configfile_path)
                    )
                )
                self.pg_configfile_path = 0
            elif not self.pg_configfile_path.exists():
                logger.warning(
                    "PostGIS connections configuration file can't be used : {} doesn't exist or is not reachable.".format(
                        str(self.pg_configfile_path)
                    )
                )
                self.pg_configfile_path = 0
            else:
                pass
        else:
            self.pg_configfile_path = 0

        # Retrieved preferred and invalid connections saved into QSettings,
        # then retrieve informations about registered database connections from QSettings
        self.dbms_specifics_infos = {}
        if self.pgis_available:
            self.dbms_specifics_infos["PostgreSQL"] = {
                "prefered_connections": [],
                "invalid_connections": [],
                "connections": [],
                "db_names": [],
            }
            self.fetch_qsettings_connections(dbms="PostgreSQL", connections_kind="prefered")
            self.fetch_qsettings_connections(dbms="PostgreSQL", connections_kind="invalid")
            self.build_connection_dict(dbms="PostgreSQL")
        else:
            logger.warning(
                "Enable to load dependencies required to handle PostgreSQL database connections : {}".format(
                    pgis_error
                )
            )
        if self.ora_available:
            self.dbms_specifics_infos["Oracle"] = {
                "prefered_connections": [],
                "invalid_connections": [],
                "connections": [],
                "db_names": [],
            }
            self.fetch_qsettings_connections(dbms="Oracle", connections_kind="prefered")
            self.fetch_qsettings_connections(dbms="Oracle", connections_kind="invalid")
            self.build_connection_dict(dbms="Oracle")
        else:
            logger.warning(
                "Enable to load dependencies required to handle Oracle database connections : {}".format(
                    ora_error
                )
            )

        # set UI module
        self.db_config_dialog = Isogeodb_connections()

        for btn in self.db_config_dialog.btnbox.buttons():
            btn_role = self.db_config_dialog.btnbox.buttonRole(btn)
            icon = btnBox_ico_dict.get(btn_role)
            if icon is not None:
                btn.setIcon(icon)

        self.db_config_dialog.btn_reload_conn.clicked.connect(self.db_conn_reload_slot)

        self.db_config_dialog.btnbox.clicked.connect(self.db_config_dialog_slot)

        self.tbl = self.db_config_dialog.tbl

    def set_qsettings_connections(self, dbms: str, connections_kind: str, li_connections: list):
        """Save the list of invalid connections in QSettings"""

        if not isinstance(li_connections, list):
            raise TypeError(
                "'li_connections' argument value should be a list, not : {}".format(
                    type(li_connections)
                )
            )
        elif not isinstance(dbms, str):
            raise TypeError("'dbms' argument value should be a str, not : {}".format(type(dbms)))
        elif dbms not in ["PostgreSQL", "Oracle"]:
            raise ValueError(
                "'dbms' argument value should be 'PostgreSQL' or 'Oracle', not : {}".format(dbms)
            )
        elif not isinstance(connections_kind, str):
            raise TypeError(
                "'connections_kind' argument value should be a str, not : {}".format(
                    type(connections_kind)
                )
            )
        elif connections_kind not in ["invalid", "prefered"]:
            raise ValueError(
                "'connections_kind' argument value should be 'invalid' or 'prefered', not : {}".format(
                    connections_kind
                )
            )
        else:
            qsettings_key = dbms_specifics_resources.get(dbms).get(
                "{}_key".format(connections_kind)
            )

        self.settings_mng.set_value(qsettings_key, li_connections)

    def fetch_qsettings_connections(self, dbms: str, connections_kind: str):
        """Retrieve the list of invalid or prefered (depending on connections_kind) connections saved in QSettings"""

        if not isinstance(dbms, str):
            raise TypeError("'dbms' argument value should be str, not : {}".format(type(dbms)))
        elif dbms not in ["PostgreSQL", "Oracle"]:
            raise ValueError(
                "'dbms' argument value should be 'PostgreSQL' or 'Oracle', not : {}".format(dbms)
            )
        elif not isinstance(connections_kind, str):
            raise TypeError(
                "'connections_kind' argument value should be a str, not : {}".format(
                    type(connections_kind)
                )
            )
        elif connections_kind not in ["invalid", "prefered"]:
            raise ValueError(
                "'connections_kind' argument value should be 'invalid' or 'prefered', not : {}".format(
                    connections_kind
                )
            )
        else:
            qsettings_key = dbms_specifics_resources.get(dbms).get(
                "{}_key".format(connections_kind)
            )
            dict_key = "{}_connections".format(connections_kind)

        if self.settings_mng.get_value(qsettings_key):
            self.dbms_specifics_infos[dbms][dict_key] = self.settings_mng.get_value(qsettings_key)
            logger.info(
                "{} {} {} connection retrieved from QSettings.".format(
                    len(self.dbms_specifics_infos.get(dbms).get(dict_key)),
                    connections_kind,
                    dbms,
                )
            )
        else:
            self.dbms_specifics_infos[dbms][dict_key] = []
            self.set_qsettings_connections(dbms, connections_kind, [])

    def config_file_parser(self, file_path: Path, connection_service: str, connection_name: str):
        """Retrieve connection parameters values stored into configuration file corresponding
        to the specified file_path.
        """
        # First, check if the configuration file can be read
        config = ConfigParser()
        try:
            config.read(file_path)
        except Exception as e:
            error_msg = "{} configuration file cannot be read : {}".format(file_path, e)
            self.pg_configfile_path = 0
            return 0, error_msg

        # Then check if a section exists into configuration file content corresponding to connection_service value
        available_connection_services = config.sections()
        if connection_service not in available_connection_services:
            error_msg = "'{}' entry is missing into '{}' configuration file content.".format(
                connection_service, file_path
            )
            return 0, error_msg
        else:
            service_params = config[connection_service]

        # Finally, check if the configuration file section content fit expectations
        service_params_name = list(service_params.keys())
        expected_params = ["host", "port", "dbname", "user", "password"]
        li_missing_params = [
            param_name
            for param_name in expected_params
            if param_name not in service_params_name
        ]
        li_empty_params = [
            param_name for param_name in expected_params if service_params[param_name] == ""
        ]
        if len(li_missing_params):
            error_msg = "Parameters missing into '{}' connection service : {}".format(
                connection_service, li_missing_params
            )
            return 0, error_msg
        elif len(li_empty_params):
            error_msg = "Parameters empty into '{}' connection service : {}".format(
                connection_service, li_empty_params
            )
            return 0, error_msg
        # and retrieve its contant if it do
        else:
            connection_dict = {
                "service": connection_service,
                "database": service_params["dbname"],
                "host": service_params["host"],
                "port": service_params["port"],
                "username": service_params["user"],
                "password": service_params["password"],
                "connection": connection_name,
            }
            return 1, connection_dict

    def qsettings_content_parser(self, dbms: str, connection_name: str):
        """Retrieve connection parameters values stored into QSettings corresponding to specific
        dbms and connection.
        """

        conn_prefix = "{}/connections/{}".format(dbms, connection_name)

        database = self.settings_mng.get_value(conn_prefix + "/database")
        host = self.settings_mng.get_value(conn_prefix + "/host")
        port = self.settings_mng.get_value(conn_prefix + "/port")
        username = self.settings_mng.get_value(conn_prefix + "/username")
        password = self.settings_mng.get_value(conn_prefix + "/password")

        connection_dict = {
            "service": "",
            "database": database,
            "host": host,
            "port": port,
            "username": username,
            "password": password,
            "connection": connection_name,
        }
        mandatory_parameters = ["database", "host", "port", "username", "password"]
        missing_params_values = [param for param in mandatory_parameters if not connection_dict.get(param, False)]
        if len(missing_params_values):
            logger.warning(
                f"'{connection_name}' {dbms} connection has some missing parameters: {', '.join(missing_params_values)}"
            )
            return 0, connection_dict
        else:
            return 1, connection_dict

    def check_connection_params_type(
        self,
        service: str = "",
        host: str = "",
        port: str = "",
        username: str = "",
        password: str = "",
        database: str = "",
        connection: str = "",
    ):
        """Check connection parameters given as arguments to methods :
        * establish_oracle_connection
        * establish_postgis_connection
        """

        error_msg = ""
        if not isinstance(host, str):
            error_msg = "'host' argument value should be str, not : {}".format(type(host))
        elif not isinstance(service, str):
            error_msg = "'service' argument value should be str, not : {}".format(type(service))
        elif not isinstance(port, str):
            error_msg = "'port' argument value should be str, not : {}".format(type(port))
        elif not isinstance(username, str):
            error_msg = "'username' argument value should be str, not : {}".format(type(username))
        elif not isinstance(password, str):
            error_msg = "'password' argument value should be str, not : {}".format(type(password))
        elif not isinstance(database, str):
            error_msg = "'database' argument value should be str, not : {}".format(type(database))
        elif not isinstance(connection, str):
            error_msg = "'connection' argument value should be str, not : {}".format(
                type(connection)
            )
        else:
            return 1

        return error_msg

    def build_connection_uri(
        self,
        service: str = "",
        host: str = "",
        port: str = "",
        username: str = "",
        password: str = "",
        database: str = "",
    ):
        """Build connection URI used by methods :
        * establish_oracle_connection
        * establish_postgis_connection
        """

        uri = QgsDataSourceUri()
        if service == "":
            uri.setConnection(
                aHost=host,
                aPort=port,
                aDatabase=database,
                aUsername=username,
                aPassword=password,
            )
        else:
            uri.setConnection(
                aService=service,
                aDatabase=database,
                aUsername=username,
                aPassword=password,
            )
            uri.setParam("username", "")

        return uri

    def establish_postgis_connection(
        self,
        prefered: bool,
        service: str = "",
        host: str = "",
        port: str = "",
        username: str = "",
        password: str = "",
        database: str = "",
        database_alias: str = "",
        connection: str = "",
    ):
        """Set the connection to a specific PostGIS database and return the corresponding QgsDataSourceUri and tables infos."""
        check_params = self.check_connection_params_type(
            service, host, port, username, password, database, connection
        )
        if check_params == 1:
            pass
        else:
            raise TypeError(check_params)

        # build the connection URI and set the connection
        uri = self.build_connection_uri(service, host, port, username, password, database)

        try:
            if qgis_full_version_int > 310:
                pgis_db_plg = PostGisDBPlugin(connection)
                c = PostGisDBConnector(uri, pgis_db_plg)
            else:
                c = PostGisDBConnector(uri)
        except Exception as e:
            logger.warning(
                "Failed to establish connection to {} PostGIS database using those informations : "
                "service:{}, host:{}, port:{}, username:{}".format(
                    database, service, host, port, username
                )
            )
            logger.error(mask_secret(str(e), password))
            return 0

        li_table_infos = [infos for infos in c.getTables()]

        return uri, li_table_infos, c

    def establish_oracle_connection(
        self,
        prefered: bool,
        service: str = "",
        host: str = "",
        port: str = "",
        username: str = "",
        password: str = "",
        database: str = "",
        database_alias: str = "",
        connection: str = "",
    ):
        """Set the connection to a specific Oracle database and return the corresponding QgsDataSourceUri and tables infos."""

        check_params = self.check_connection_params_type(
            service, host, port, username, password, database, connection
        )
        if check_params == 1:
            pass
        else:
            raise TypeError(check_params)

        # build the connection URI and set the connection
        uri = self.build_connection_uri(service, host, port, username, password, database)
        db_desc = (
            "{} Oracle database using those informations : "
            "service:{}, host:{}, port:{}, username:{}".format(
                database, service, host, port, username
            )
        )

        try:
            ora_db_plg = connection
            c = OracleDBConnector(uri, ora_db_plg)
        except Exception as e:
            logger.warning("Faile to establish connection to " + db_desc)
            logger.error(mask_secret(str(e), password))
            return 0

        try:
            geom_column_response = c._fetchall(c._execute(None, ora_geom_column_request))
        except Exception as e:
            logger.error("Unable to retrieve spatial tables and views from " + db_desc)
            logger.error(mask_secret(str(e), password))
            return uri, []

        sql_request = available_ora_datasets_request.replace("$(USERNAME)", username)
        try:
            available_datasets = c._fetchall(c._execute(None, sql_request))
        except Exception as e:
            logger.error("Unable to retrieve tables and views from " + db_desc)
            logger.error(mask_secret(str(e), password))
            return uri, []
        li_tables_infos = geom_column_response + [
            row[0].split(".") + [None] + [None]
            for row in available_datasets
            if all(row[0] != ".".join(geom_column[:2]) for geom_column in geom_column_response)
        ]
        return uri, li_tables_infos, c

    def build_connection_dict(self, dbms: str, skip_invalid: bool = True):
        """Build the dict that stores informations about PostgreSQL or Oracle connections."""

        if not isinstance(dbms, str):
            raise TypeError("'dbms' argument value should be str, not : {}".format(type(dbms)))
        elif dbms not in ["PostgreSQL", "Oracle"]:
            raise ValueError(
                "'dbms' argument value should be 'PostgreSQL' or 'Oracle', not : {}".format(dbms)
            )
        else:
            dbms_prefix = "{}/connections/".format(dbms)

        li_connections = []
        li_db_names = []
        li_db_aliases = []

        # Loading connections saved into QGIS Settings
        for k in sorted(self.settings_mng.allKeys()):
            if k.startswith(dbms_prefix) and k.endswith("/database") and len(k.split("/")) == 4:
                connection_name = k.split("/")[2]

                password_saved = self.settings_mng.get_value(dbms_prefix + connection_name + "/savePassword")
                user_saved = self.settings_mng.get_value(dbms_prefix + connection_name + "/saveUsername")
                connection_service = self.settings_mng.get_value(dbms_prefix + connection_name + "/service")

                # For connections configured using config file and service
                if connection_service != "" and self.pg_configfile_path and dbms == "PostgreSQL":
                    connection_dict = self.config_file_parser(
                        self.pg_configfile_path, connection_service, connection_name
                    )
                    if connection_dict[0]:
                        connection_dict = connection_dict[1]
                    else:
                        logger.warning(connection_dict[1])
                        continue
                # For "traditionally" registered connections
                elif password_saved == "true" and user_saved == "true":  # pragma: allowlist secret
                    connection_dict = self.qsettings_content_parser(
                        dbms=dbms, connection_name=connection_name
                    )
                    if connection_dict[0]:
                        connection_dict = connection_dict[1]
                    else:
                        continue
                else:
                    continue

                if (
                    connection_name
                    in self.dbms_specifics_infos.get(dbms).get("invalid_connections")
                    and skip_invalid
                ):
                    pass
                else:
                    if connection_dict.get("connection") in self.dbms_specifics_infos.get(dbms).get(
                        "prefered_connections"
                    ):
                        connection_dict["prefered"] = 1
                    else:
                        connection_dict["prefered"] = 0

                    li_connections.append(connection_dict)

                    if connection_dict.get("database") not in li_db_names:
                        li_db_names.append(connection_dict.get("database"))
                    else:
                        pass
            else:
                pass

        # Loading connections saved into Isogeo Plugin Settings
        self.settings_mng.load_db_connections()
        if dbms in self.settings_mng.db_connections_content:
            for conn_dict in self.settings_mng.db_connections_content.get(dbms):
                connection_name = conn_dict.get("connection_name")

                if all(
                    conn_dict.get(key, "") != ""
                    for key in [
                        "database",
                        "host",
                        "port",
                        "username",
                        "password",
                        "connection_name",
                    ]
                ):
                    connection_dict = {
                        "service": "",
                        "database": conn_dict.get("database"),
                        "database_alias": conn_dict.get("database_alias", ""),
                        "host": conn_dict.get("host"),
                        "port": conn_dict.get("port"),
                        "username": conn_dict.get("username"),
                        "password": conn_dict.get("password"),  # pragma: allowlist secret
                        "connection": connection_name,
                    }
                elif all(
                    conn_dict.get(key, "") == ""
                    for key in [
                        "database",
                        "host",
                        "port",
                        "username",
                        "password",
                        "connection_name",
                    ]
                ):
                    continue
                else:
                    logger.warning(
                        "Invalid {} connection loaded from db_connections.json file : {}".format(
                            dbms, {k: v for k, v in conn_dict.items() if k != "password"}
                        )
                    )
                    continue

                if (
                    connection_name
                    in self.dbms_specifics_infos.get(dbms).get("invalid_connections")
                    and skip_invalid
                ):
                    pass
                else:
                    if connection_dict.get("connection") in self.dbms_specifics_infos.get(dbms).get(
                        "prefered_connections"
                    ):
                        connection_dict["prefered"] = 1
                    else:
                        connection_dict["prefered"] = 0

                    li_connections.append(connection_dict)

                    if connection_dict.get("database") not in li_db_names:
                        li_db_names.append(connection_dict.get("database"))
                    else:
                        pass

                    if (
                        connection_dict.get("database_alias", "") != ""
                        and connection_dict.get("database_alias") not in li_db_aliases
                    ):
                        li_db_aliases.append(connection_dict.get("database_alias"))
                    else:
                        pass
        else:
            pass

        self.dbms_specifics_infos[dbms]["connections"] = li_connections
        self.dbms_specifics_infos[dbms]["db_names"] = li_db_names
        self.dbms_specifics_infos[dbms]["db_aliases"] = li_db_aliases

        self.set_qsettings_connections(
            dbms,
            "invalid",
            self.dbms_specifics_infos.get(dbms).get("invalid_connections"),
        )

    def fill_db_config_tbl(self, dbms):
        """Fill the dialog table from informations about specified DBMS database embed connection"""

        if not isinstance(dbms, str):
            raise TypeError("'dbms' argument value should be str, not : {}".format(type(dbms)))
        elif dbms not in ["PostgreSQL", "Oracle"]:
            raise ValueError(
                "'dbms' argument value should be 'PostgreSQL' or 'Oracle', not : {}".format(dbms)
            )
        else:
            pass

        # Clean and initiate the tab
        self.tbl.clear()
        li_header_labels = [
            self.tr(
                "Database",
                context=__class__.__name__,
            ),
            self.tr(
                "Connection",
                context=__class__.__name__,
            ),
        ]
        self.tbl.setHorizontalHeaderLabels(li_header_labels)
        self.tbl.setRowCount(0)

        # Fill the tab
        row_index = 0
        for dbname in self.dbms_specifics_infos.get(dbms).get("db_names"):
            li_db_conn = [
                conn
                for conn in self.dbms_specifics_infos.get(dbms).get("connections")
                if conn.get("database") == dbname
            ]
            # Add a line to the tab only if there is several connections
            if len(li_db_conn) > 1:
                self.tbl.insertRow(row_index)
                # COLUMN 1 - database name
                dbname_item = QLabel()
                dbname_item.setText(dbname)
                dbname_item.setMargin(5)
                self.tbl.setCellWidget(row_index, 0, dbname_item)

                # COLUMN 2 - connections ComboBox
                cbb_conn = QComboBox()
                cbb_conn.addItem(" - ", 0)
                # fill combobox
                sorted(li_db_conn, key=lambda i: i["database"])
                current_index = 0
                index = 1
                for connection in li_db_conn:
                    cbb_conn.addItem(connection.get("connection"), 1)
                    if connection.get("prefered"):
                        current_index = index
                    else:
                        pass
                    index += 1
                cbb_conn.setCurrentIndex(current_index)
                self.tbl.setCellWidget(row_index, 1, cbb_conn)
                row_index += 1
            else:
                # self.tbl.removeRow(row_index)
                pass

        hheader = self.tbl.horizontalHeader()
        vheader = self.tbl.verticalHeader()
        hheader.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        vheader.setMinimumSectionSize(10)

    def open_db_config_dialog(self, dbms: str):
        """Build the dialog table from informations about specified DBMS database embed connection,
        then display the dialog window to the user"""

        if not isinstance(dbms, str):
            raise TypeError("'dbms' argument value should be str, not : {}".format(type(dbms)))
        elif dbms not in ["PostgreSQL", "Oracle"]:
            raise ValueError(
                "'dbms' argument value should be 'PostgreSQL' or 'Oracle', not : {}".format(dbms)
            )
        else:
            label = dbms_specifics_resources.get(dbms).get("label")
            windowIcon = dbms_specifics_resources.get(dbms).get("windowIcon")

        self.db_config_dialog.setWindowIcon(windowIcon)
        windowTitle = label + self.tr(
            " - Configuration of database connections", context=__class__.__name__
        )
        self.db_config_dialog.setWindowTitle(windowTitle)
        dialog_label = self.tr("Choose the embed connection to be used to access to each {} database", context=__class__.__name__).format(label)

        self.db_config_dialog.label.setText(dialog_label)
        self.fill_db_config_tbl(dbms)
        self.db_config_dialog.open()

    def db_config_dialog_slot(self, btn: QAbstractButton):
        """Called when one of the 3 dialog button box is clicked to execute appropriate operations."""

        self.db_config_dialog.setCursor(hourglass_cursor)

        if "Oracle" in self.db_config_dialog.windowTitle():
            dbms = "Oracle"
        else:
            dbms = "PostgreSQL"

        btn_role = self.db_config_dialog.btnbox.buttonRole(btn)

        # If "Save" button was clicked
        if btn_role == QDialogButtonBox.ButtonRole.AcceptRole:
            row_count = self.tbl.rowCount()
            li_connection_name = []
            # Retrieve the option selected in each comboboxes
            for i in range(0, row_count):
                cbbox = self.tbl.cellWidget(i, 1)
                current_userData = cbbox.itemData(cbbox.currentIndex())
                if current_userData:
                    li_connection_name.append(cbbox.currentText())
                else:
                    pass
            # If options have been selected, store user preferences
            self.dbms_specifics_infos[dbms]["prefered_connections"] = li_connection_name
            self.build_connection_dict(dbms=dbms)
            self.set_qsettings_connections(dbms, "prefered", li_connection_name)
        # If "Cancel" button was clicked
        elif btn_role == QDialogButtonBox.ButtonRole.RejectRole:
            pass
        # If "Reset" button was clicked
        elif btn_role == QDialogButtonBox.ButtonRole.ResetRole:
            self.fill_db_config_tbl(dbms)
        else:
            logger.warning(
                "Unexpected buttonRole : {} (https://doc.qt.io/qt-5/qdialogbuttonbox.html#ButtonRole-enum)".format(
                    btn_role
                )
            )
        self.db_config_dialog.setCursor(arrow_cursor)

    def db_conn_reload_slot(self):
        """Called when 'Reload embed connection(s)' is clicked to execute appropriate operations."""

        self.db_config_dialog.setCursor(hourglass_cursor)

        if "Oracle" in self.db_config_dialog.windowTitle():
            dbms = "Oracle"
        else:
            dbms = "PostgreSQL"

        self.dbms_specifics_infos[dbms]["invalid_connections"] = []
        self.build_connection_dict(dbms=dbms, skip_invalid=False)
        self.fill_db_config_tbl(dbms)

        self.db_config_dialog.setCursor(arrow_cursor)

        return
