# -*- coding: utf-8 -*-

# Standard library
import logging
import json
import base64
from urllib.parse import urlencode
from functools import partial

# PyQGIS
from qgis.core import Qgis, QgsNetworkAccessManager, QgsMessageLog

# PyQT
from qgis.PyQt.QtCore import QByteArray, QUrl, pyqtSignal, QObject
from qgis.PyQt.QtNetwork import QNetworkRequest, QNetworkReply, QSslError

# ############################################################################
# ########## Globals ###############
# ##################################

from .. import PLG_LOGGER_NAME

logger = logging.getLogger(PLG_LOGGER_NAME)
# reply errors are compared with named members, not codes: PyQt6 (QGIS 4) enums are neither equal
# nor comparable to ints
NetworkError = QNetworkReply.NetworkError
PROXY_ERRORS = (
    NetworkError.ProxyConnectionRefusedError, NetworkError.ProxyConnectionClosedError,
    NetworkError.ProxyNotFoundError, NetworkError.ProxyTimeoutError,
    NetworkError.ProxyAuthenticationRequiredError,
)

# ############################################################################
# ########## Classes ###############
# ##################################


class ApiRequester(QObject):
    """Basic class to manage direct interactions with Isogeo's API :
    - Authentication request for token
    - Request about application's shares
    - Request about ressources
    - Building request URLs
    - Parsing API's answer tags
    """

    api_sig = pyqtSignal(str)
    search_sig = pyqtSignal(dict, dict)
    details_sig = pyqtSignal(dict, dict)
    shares_sig = pyqtSignal(list)
    def __init__(self):
        # inheritance
        super().__init__()

        self.tr = None
        # API client parameters :
        # creds
        self.app_id = ""
        self.app_secret = ""  # nosec B105
        # URL
        self.api_url_base = ""
        self.api_url_token = ""  # nosec B105

        # Requesting operation attributes
        # manage requesting
        self.loopCount = 0
        # make request
        self.qnam = QgsNetworkAccessManager.instance()
        self.token = ""  # nosec B105
        self.currentUrl = ""
        # Python references to the replies in flight: without them, a reply wrapper can be garbage
        # collected before it finishes, and its finished -> handle_reply connection with it
        self.pending_replies = set()

    def setup_api_params(self, dict_params: dict):
        """Store API parameters of the application (URLs and credentials) in class
        attributes.

        :param dict dict_params: a dict containing API parameters provided
        by Authenticator().manage_api_initialization method.
        """
        logger.debug("Setting api parameters")
        self.app_id = dict_params.get("app_id", "")
        self.app_secret = dict_params.get("app_secret", "")
        self.api_url_base = dict_params.get("url_base", "")
        self.api_url_token = dict_params.get("url_token", "")
        # sending an authentication request once API parameters are storer
        self.send_request("token")

    def create_request(self, request_type: str):
        """Creates a QNetworkRequest() with appropriate headers and URL according to the
        'request_type' parameter.

        :param str request_type: type of request to create. Options:
            - 'token'
            - 'search'
            - 'details'
            - 'shares'

        :returns: the QNetworkRequest to send to the Isogeo's API

        :rtype: QNetworkRequest
        """
        # creating headers (same steps whatever request_type value)
        header_value = QByteArray()
        header_name = QByteArray()
        header_name.append(b"Authorization")
        # for token request
        if request_type == "token":
            # filling request header with credentials
            header_value.append(b"Basic ")
            header_value.append(
                base64.b64encode("{}:{}".format(self.app_id, self.app_secret).encode())
            )
            # creating the QNetworkRequest from oAuth2 authentication URL
            request = QNetworkRequest(QUrl(self.api_url_token))
            # creating and setting the 'Content-type header'
            ct_header_value = QByteArray()
            # API v3 ignores a token body not declared form-urlencoded
            ct_header_value.append(b"application/x-www-form-urlencoded")
            request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, ct_header_value)
        # for other request_type, setting appropriate url
        else:
            if request_type == "shares":
                url = QUrl("{}/shares".format(self.api_url_base))
            elif request_type == "search" or request_type == "details":
                url = QUrl(self.currentUrl)
            else:
                logger.debug("Unknown request type asked : {}".format(request_type))
                raise ValueError
            # filling request header with token
            header_value.append(self.token.encode() if isinstance(self.token, str) else self.token)
            request = QNetworkRequest(url)
        # creating QNetworkRequest from appropriate url
        request.setRawHeader(header_name, header_value)
        return request

    def send_request(self, request_type: str = "search"):
        """Sends a request to the Isogeo's API using QNetworkRequestManager. That's the
        handle_reply method which get the API's response. See below.

        :param str request_type: type of request to send. Options:
            - 'token'
            - 'search'
            - 'details'
            - 'shares'
        """
        logger.info("-------------- Sending a '{}' request --------------".format(request_type))
        # creating the QNetworkRequest appropriate to the request_type
        request = self.create_request(request_type)
        # post request for 'token' request
        if request_type == "token":
            data = QByteArray()
            data.append(urlencode({"grant_type": "client_credentials"}).encode())
            reply = self.qnam.post(request, data)
        # get request for other
        else:
            reply = self.qnam.get(request)
        # to catch SSL errors
        # (see https://github.com/isogeo/isogeo-plugin-qgis/issues/266)
        reply.sslErrors.connect(self.ssl_error_catcher)
        # since https://github.com/isogeo/isogeo-plugin-qgis/issues/288, the slot is
        # connected to the request's signal and no more to QgsNetworkAccessManager's one
        # because otherwise, the plugin doesn't work on QGIS 3.6.x
        # Each reply keeps its own handler until handle_reply frees it, even if another request
        # is sent meanwhile (otherwise the UI would stay disabled).
        reply.finished.connect(partial(self.handle_reply, reply))
        self.pending_replies.add(reply)
        return

    def handle_reply(self, reply: QNetworkReply):
        """Slot to QNetworkAccessManager.finished signal who handles the API's response
        to any type of request: 'token', 'search', 'shares' or 'details'.

        The request's type is identified from the url of the request from which the
        answer comes. Depending on the reply's content validity and the request's type,
        an appropriated signal is emitted with different data's value.

        - api_sig is emitted when a token request is handled or when there is a problem
        with the API response. 2 slots are connected to api_sig:

            - Isogeo.token_slot: it calls the necessary methods to initialize the plugin
            when authentication is successful (when "ok" is emitted) and disables the
            plugin when it's not (when other than "ok" str is emitted).

            - UserInformer.request_slot: it displays to user the appropriated message
            when a problem with the API response is detected (when other than "ok" str
            is emitted) depending on the origin of the problem.

        - search_sig is emitted when the API response to a search request is handled.
        Isogeo.search_slot() is connected to this signal

        - details_sig is emitted when the API response to a details request is handled.
        MetadataDisplayer.show_complete_md() is connected to this signal

        - shares_sig is emitted when the API response to a shares request is handled.
        SharesParser.send_share_info() is connected to this signal

        :param QNetworkReply reply: Isogeo API response
        """
        self.pending_replies.discard(reply)
        err = reply.error()
        err_txt = reply.errorString()
        # retrieving API reply content and origin request's URL
        url = reply.url().toString()
        bytarray = reply.readAll()
        content = bytarray.data().decode("utf8")

        httpStatus = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        httpStatusMessage = reply.attribute(QNetworkRequest.Attribute.HttpReasonPhraseAttribute)

        logger.info("API answer from {}".format(url))
        logger.info("Status code: {} - Response message: {}".format(httpStatus, httpStatusMessage))
        try:
            parsed_content = json.loads(content)
        except ValueError as e:
            parsed_content = content
            if "No JSON object could be decoded" in str(e):
                logger.error("{} --> Internet connection failed".format(str(e)))
                self.api_sig.emit("internet_issue")
                return
            else:
                try:
                    logger.error("API's response content cannot be loaded : {}".format(content))
                except Exception as e:
                    logger.error("API's response content issue : {}".format(e))
        # error detected
        if err != NetworkError.NoError:
            logger.info("Error detected : {} - {}".format(err, err_txt))
            # request aborted
            if err == NetworkError.OperationCanceledError:
                logger.debug("Request canceled via a call to abort()")
                return
            # authorization needed because token expired
            elif err == NetworkError.AuthenticationRequiredError:
                logger.debug("Token expired. Renewing it.")
                if self.loopCount < 3:
                    self.loopCount += 1
                    self.send_request("token")
                else:
                    logger.error(
                        "Invalid API token. 204 Error for the third time. URLs specified into "
                        "config.json file may not be compliant."
                    )
                    self.api_sig.emit("config_issue")
            # proxy issue
            elif err in PROXY_ERRORS:
                logger.error("Request to the API failed. Proxy issue code received")
                self.api_sig.emit("proxy_issue")
            # invalid credentials
            elif err == NetworkError.ProtocolInvalidOperationError:
                logger.error("Request to the API failed. Creds may be invalid")
                self.api_sig.emit("creds_issue")
            # unknown error
            else:
                logger.warning(
                    "Request to the API failed. Unknown error."
                    "\n API's reply content : {}".format(parsed_content)
                )
                self.api_sig.emit("unknown_error")
        # working cases
        elif content != "":
            # for token request, one signal is emitted passing a string whose
            # value depend on the reply content
            if "token" in url:
                logger.debug("Handling reply to a 'token' request")

                if "access_token" in parsed_content:
                    logger.debug("Authentication succeeded, access token retrieved.")

                    QgsMessageLog.logMessage(
                        message="Authentication succeeded", tag="Isogeo", level=Qgis.MessageLevel.Info
                    )

                    # storing token
                    self.token = "Bearer " + parsed_content.get("access_token")
                    self.api_sig.emit("ok")

                elif "error" in parsed_content:
                    logger.error(
                        "Authentication request failed. 'error' in parsed_content, may be "
                        "because of invalid credentials \n API's reply content : {}".format(
                            parsed_content
                        )
                    )
                    self.api_sig.emit("creds_issue")

                else:
                    logger.warning(
                        "Authentication request failed. API's reply's has an unexpected form."
                        "\n API's reply content : {}".format(parsed_content)
                    )
                    self.api_sig.emit("unkown_reply")

            # for other types of request, a different signal is emitted depending
            # on the type of request but always passing the reply's content
            else:
                self.loopCount = 0
                if "shares" in url:
                    logger.debug("Handling reply to a 'shares' request")
                    self.shares_sig.emit(parsed_content)
                elif "resources/search?" in url:
                    logger.debug("Handling reply to a 'search' request")
                    self.search_sig.emit(parsed_content, self.get_tags(parsed_content.get("tags")))
                elif "resources/" in reply.url().toString():
                    logger.debug("Handling reply to a 'details' request")
                    self.details_sig.emit(parsed_content, self.get_tags(parsed_content.get("tags")))
                else:
                    logger.debug("Unknown reply type : {}".format(parsed_content))
        # no errors detected but empty API's reply content
        else:
            if self.loopCount < 3:
                self.loopCount += 1
                self.send_request("token")
            else:
                logger.error(
                    "Request to the API failed. Empty reply for the third time. "
                    "Either no catalog is shared with the plugin, or there is no "
                    "Internet connection."
                )
                self.api_sig.emit("shares_issue")

        reply.deleteLater()
        return

    def ssl_error_catcher(self, ssl_errors: QSslError):
        """Slot connected to QNetworkReply.sslErrors signal to log potential errors due
        to SSL certificate issues occurring when the plugin is interacting with the API

        :param QSslError:
        """
        if isinstance(ssl_errors, list):
            for error in ssl_errors:
                logger.info("SSL error caught : '{}'".format(error.errorString()))
        else:
            logger.info("SSL error caught : '{}'".format(ssl_errors.errorString()))
        return

    def build_request_url(self, params: dict):
        """Builds the request url according to the user selection. These URLs
        are used by create_request.

        :param dict params: a dictionary provided by Isogeo().get_params
        method

        :returns: the URL to send to the Isogeo's API for a search request.

        :rtype: str
        """
        # Base url for a request to Isogeo API
        url = "{}/resources/search?".format(self.api_url_base)
        # Build the url according to the params
        if params.get("text") != "":
            filters = params.get("text") + " "
        else:
            filters = ""
        # Keywords
        for keyword in params.get("keys"):
            filters += keyword + " "
        # Owner
        if params.get("owners") is not None:
            filters += params.get("owners") + " "
        # SRS
        if params.get("srs") is not None:
            filters += params.get("srs") + " "
        # groupTheme keywords
        if params.get("groupTheme") is not None:
            filters += params.get("groupTheme") + " "
        # INSPIRE keywords
        if params.get("inspire") is not None:
            filters += params.get("inspire") + " "
        # Format
        if params.get("formats") is not None:
            filters += params.get("formats") + " "
        # Data type
        if params.get("datatype") is not None:
            filters += params.get("datatype") + " "
        # Contact
        if params.get("contacts") is not None:
            filters += params.get("contacts") + " "
        # License
        if params.get("licenses") is not None:
            filters += params.get("licenses") + " "
        # Formatting the filters
        if filters != "":
            filters = "q=" + filters[:-1]
        # Geographical filter (no coordinates, e.g. map canvas without extent: no box)
        if params.get("geofilter") is not None and params.get("coord"):
            filters += "&box={0}&rel={1}".format(params.get("coord"), params.get("operation"))
        # Sorting order and direction
        if params.get("show"):
            filters += "&ob={0}&od={1}".format(params.get("ob"), params.get("od"))
            filters += "&_include=serviceLayers,layers,limitations"
            limit = 10
        else:
            limit = 0
        # Limit and offset
        offset = (params.get("page") - 1) * 10
        filters += "&_limit={0}&_offset={1}".format(limit, offset)
        # Language
        filters += "&_lang={0}".format(params.get("lang"))
        # BUILDING FINAL URL
        url += filters
        # method ending
        return url

    def get_tags(self, tags: dict):
        """This parse the tags contained in API_answer[tags] and class them so
        they are more easy to handle in other function such as update_fields()

        :param dict tags: a dict of tags as they are return by the API

        return: a dict containing one dict for each type of tags

        rtype: dict(dict)
        """
        # set dicts
        actions = {}
        contacts = {}
        formats = {}
        inspire = {}
        groupTheme = {}
        keywords = {}
        licenses = {}
        md_types = {}
        owners = {}
        srs = {}
        # unused = {}
        # 0/1 values
        compliance = 0
        type_dataset = 0
        # parsing tags
        for tag in sorted(tags.keys()):
            # actions
            if tag.startswith("action"):
                actions[tags.get(tag, tag)] = tag
                continue
            # compliance INSPIRE
            elif tag.startswith("conformity"):
                compliance = 1
                continue
            # contacts
            elif tag.startswith("contact"):
                contacts[tags.get(tag)] = tag
                continue
            # formats
            elif tag.startswith("format"):
                formats[tags.get(tag)] = tag
                continue
            # group themes
            elif tag.startswith("keyword:gr"):
                groupTheme[tags.get(tag)] = tag
                continue
            # INSPIRE themes
            elif tag.startswith("keyword:in"):
                inspire[tags.get(tag)] = tag
                continue
            # keywords
            elif tag.startswith("keyword:is"):
                keywords[tags.get(tag)] = tag
                continue
            # licenses
            elif tag.startswith("license"):
                licenses[tags.get(tag)] = tag
                continue
            # owners
            elif tag.startswith("owner"):
                owners[tags.get(tag)] = tag
                continue
            # SRS
            elif tag.startswith("coordinate-system"):
                srs[tags.get(tag)] = tag
                continue
            # types
            elif tag.startswith("type"):
                md_types[tags.get(tag)] = tag
                if tag in ("type:vector-dataset", "type:raster-dataset", "type:no-geo-dataset"):
                    type_dataset += 1
                continue
            # ignored tags
            else:
                # unused[tags.get(tag, tag)] = tag
                continue

        # override API tags to allow all datasets filter - see #210
        if type_dataset > 1:
            md_types[self.tr("Dataset", context=__class__.__name__)] = "type:dataset"
        else:
            pass

        # storing dicts
        tags_parsed = {
            "actions": actions,
            "compliance": compliance,
            "contacts": contacts,
            "formats": formats,
            "inspire": inspire,
            "groupTheme": groupTheme,
            "keywords": keywords,
            "licenses": licenses,
            "owners": owners,
            "srs": srs,
            "datatype": md_types,
        }

        # method ending
        logger.info("Tags retrieved")
        return tags_parsed


# #############################################################################
# ##### Stand alone program ########
# ##################################
if __name__ == "__main__":
    """Standalone execution."""
